"""Typed boundaries for E01–E08 and a single synchronous adapter call."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol, TypeVar

from ai.contracts.capture import CaptureEvent, CaptureScreen
from ai.contracts.core import (
    V1,
    ArtifactRef,
    CompatibilityError,
    ContractError,
    ContractVersion,
    Envelope,
    require,
    text,
    validate_payload,
)
from ai.contracts.decision import Action, DecisionInput, DecisionOutput
from ai.contracts.delivery import ARManifest, FinalizationInput, MeshManifest
from ai.contracts.reconstruction import (
    MetricAssessment,
    MetricInput,
    PreviewPhase,
    QualityInput,
    QualityReport,
    ReconstructionInput,
    ReconstructionUpdate,
)
from ai.contracts.spatial import SpatialInput, SpatialResult
from ai.registry import ComputeDevice, ConfigPin, EngineId, ModelKey, ModelRegistry, RegistryEntry

InputContra = TypeVar("InputContra", contravariant=True)
OutputCo = TypeVar("OutputCo", covariant=True)


@dataclass(frozen=True, slots=True)
class EngineContext:
    job_id: str
    model: ModelKey
    config: ConfigPin
    device: ComputeDevice

    def __post_init__(self) -> None:
        text(self.job_id, "job ID")
        require(isinstance(self.device, ComputeDevice), "unknown compute device")


class EngineAdapter(Protocol[InputContra, OutputCo]):
    @property
    def adapter_id(self) -> str: ...

    @property
    def engine(self) -> EngineId: ...

    @property
    def contract_version(self) -> ContractVersion: ...

    @property
    def implementation(self) -> ArtifactRef: ...

    def process(self, payload: InputContra, context: EngineContext) -> OutputCo: ...


@dataclass(frozen=True, slots=True)
class EngineContract[Input, Output]:
    engine: EngineId
    input_type: type[Input]
    output_type: type[Output]
    related: Callable[[Input, Output], bool]
    version: ContractVersion = V1
    operation: str | None = None

    @property
    def input_schema(self) -> str:
        return f"{self.schema_prefix}.input"

    @property
    def output_schema(self) -> str:
        return f"{self.schema_prefix}.output"

    @property
    def schema_prefix(self) -> str:
        engine = self.engine.lower()
        return f"{engine}.{self.operation}" if self.operation is not None else engine


CAPTURE = EngineContract(
    EngineId.CAPTURE,
    CaptureEvent,
    CaptureScreen,
    lambda event, screen: screen.assessment.event == event,
)
SPATIAL = EngineContract(
    EngineId.SPATIAL,
    SpatialInput,
    SpatialResult,
    SpatialInput.matches_result,
)
RECONSTRUCTION = EngineContract(
    EngineId.RECONSTRUCTION,
    ReconstructionInput,
    ReconstructionUpdate,
    lambda request, result: (
        result.assessment == request.spatial.assessment and result.before == request.before
    ),
)
METRIC = EngineContract(
    EngineId.METRIC,
    MetricInput,
    MetricAssessment,
    MetricInput.matches_result,
)
QUALITY = EngineContract(
    EngineId.QUALITY,
    QualityInput,
    QualityReport,
    lambda request, report: report.state == request.update.after,
)
DECISION = EngineContract(
    EngineId.DECISION,
    DecisionInput,
    DecisionOutput,
    lambda request, decision: (
        decision.capture == request.capture
        and {view.candidate_id for view in decision.ranked_views}
        <= {view.identifier for view in request.views}
        and (
            decision.selected.action is not Action.STOP_COMPLETE
            or (
                request.capture.accepted_for_reconstruction
                and request.quality is not None
                and request.quality.state.phase is PreviewPhase.PREVIEW
            )
        )
    ),
)
FINALIZATION = EngineContract(
    EngineId.FINALIZATION,
    FinalizationInput,
    MeshManifest,
    lambda request, mesh: mesh.source == request,
)
AR = EngineContract(EngineId.AR, MeshManifest, ARManifest, lambda mesh, report: report.mesh == mesh)


class AdapterFault(RuntimeError):
    """A known adapter failure with a declared retry signal."""

    def __init__(self, code: str, *, retryable: bool = False) -> None:
        text(code, "adapter failure code")
        self.code = code
        self.retryable = retryable
        super().__init__(code)


class EngineExecutionError(RuntimeError):
    """A failed invocation carrying the engine, job, failure code and retry signal."""

    def __init__(self, engine: EngineId, job_id: str, code: str, retryable: bool) -> None:
        self.engine = engine
        self.job_id = job_id
        self.code = code
        self.retryable = retryable
        super().__init__(f"{engine} job {job_id}: {code}")


def execute[Input, Output](
    contract: EngineContract[Input, Output],
    request: Envelope[Input],
    adapter: EngineAdapter[Input, Output],
    context: EngineContext,
    registry: ModelRegistry,
    *,
    verify_output: Callable[[Output], None] | None = None,
) -> Envelope[Output]:
    if type(request) is not Envelope:
        raise CompatibilityError("request must be a Python contract envelope")
    payload = request.expect(contract.input_schema, contract.version, contract.input_type)

    entry = registry.resolve(context.model)
    if (
        entry.engine is not contract.engine
        or adapter.engine is not contract.engine
        or entry.contract_version != contract.version
        or adapter.contract_version != contract.version
        or entry.adapter_id != adapter.adapter_id
        or entry.implementation != adapter.implementation
        or context.device not in entry.devices
    ):
        raise CompatibilityError("adapter, registry revision, engine, version or device mismatch")

    try:
        result = adapter.process(payload, context)
    except AdapterFault as error:
        raise EngineExecutionError(
            contract.engine, context.job_id, error.code, error.retryable
        ) from error
    except ContractError as error:
        raise EngineExecutionError(
            contract.engine, context.job_id, "invalid_adapter_output", False
        ) from error
    except Exception as error:
        raise EngineExecutionError(
            contract.engine, context.job_id, "adapter_error", False
        ) from error

    try:
        validate_payload(result, contract.output_type)
        require(contract.related(payload, result) is True, "output is unrelated to the request")
    except Exception as error:
        raise EngineExecutionError(
            contract.engine, context.job_id, "invalid_adapter_output", False
        ) from error
    if verify_output is not None:
        try:
            verify_output(result)
        except AdapterFault as error:
            raise EngineExecutionError(
                contract.engine, context.job_id, error.code, error.retryable
            ) from error
        except (ValueError, OSError) as error:
            raise EngineExecutionError(
                contract.engine, context.job_id, "artifact_verification_failed", False
            ) from error
    return Envelope(contract.output_schema, contract.version, result)


@dataclass(frozen=True, slots=True)
class EngineStep:
    entry: RegistryEntry | None
    error_code: str | None = None
    retryable: bool = False


class EngineRun:
    """Collect the provider outcomes of one attempt through the existing engine boundary."""

    def __init__(self, registry: ModelRegistry) -> None:
        self.registry = registry
        self.steps: dict[EngineId, EngineStep] = {}

    def invoke[Input, Output](
        self,
        contract: EngineContract[Input, Output],
        payload: Input,
        adapter: EngineAdapter[Input, Output],
        context: EngineContext,
        *,
        verify_output: Callable[[Output], None],
    ) -> Output:
        entry = None
        require(contract.engine not in self.steps, "engine already invoked in this attempt")
        request = Envelope(contract.input_schema, contract.version, payload)
        try:
            entry = self.registry.resolve(context.model)
            result = execute(
                contract, request, adapter, context, self.registry, verify_output=verify_output
            )
        except CompatibilityError as error:
            code = "incompatible_engine_binding"
            self.steps[contract.engine] = EngineStep(entry, code)
            raise EngineExecutionError(contract.engine, context.job_id, code, False) from error
        except EngineExecutionError as error:
            self.steps[contract.engine] = EngineStep(entry, error.code, error.retryable)
            raise
        self.steps[contract.engine] = EngineStep(entry)
        return result.payload
