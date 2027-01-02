import type { Research, OperationalStatus } from "./e06";

/**
 * Proposed product API types. Names and values are shared with the Python contracts where one
 * exists: Knowledge and Observation (ai/contracts/core.py), MetricStatus
 * (ai/contracts/reconstruction.py), DecisionAction (ai/contracts/decision.py, E06),
 * CaptureDisposition (ai/contracts/capture.py) and AssetScale (ai/ar_model.py).
 */

/** Opaque 32-character lowercase hex, as in backend/schemas.py HEX_ID. */
export type Id = string;
export type IsoTime = string;

export type Knowledge = "measured" | "estimated" | "inferred" | "unknown";
export interface Observation<T> {
  value: T | null;
  knowledge: Knowledge;
  /** Why the value is missing or how it was obtained. */
  reason?: string;
}

// Restaurant ---------------------------------------------------------------------------------

export type ThemeId = "aubergine" | "basil" | "ember" | "ink" | "saffron";
export interface Branding {
  theme: ThemeId;
  monogram: string;
  tagline: string;
  coverImageUrl: string | null;
}
export interface Restaurant {
  id: Id;
  slug: string;
  name: string;
  cuisine: string;
  description: string;
  address: string;
  phone: string;
  hours: string;
  currency: CurrencyCode;
  branding: Branding;
  onboarded: boolean;
}
export type CurrencyCode = "USD" | "EUR" | "GBP" | "ILS";
export type RestaurantInput = Omit<Restaurant, "id" | "onboarded">;

/** Demo identity. It proves nothing and grants nothing; real authorization is server-side. */
export interface Account {
  id: Id;
  name: string;
  email: string;
  restaurantId: Id | null;
}

// Menu ---------------------------------------------------------------------------------------

export interface Category {
  id: Id;
  name: string;
  position: number;
}

export const ALLERGENS = [
  "gluten", "crustaceans", "eggs", "fish", "peanuts", "soy", "milk",
  "nuts", "celery", "mustard", "sesame", "sulphites", "lupin", "molluscs",
] as const;
export type Allergen = (typeof ALLERGENS)[number];
export const DIETS = ["vegetarian", "vegan", "spicy"] as const;
export type Diet = (typeof DIETS)[number];

export interface DishImage {
  id: Id;
  url: string;
  alt: string;
  /** `synthetic_demo` pictures are renders shipped with this app, not photographs. */
  source: "synthetic_demo" | "restaurant_upload";
}
export interface Dish {
  id: Id;
  categoryId: Id;
  name: string;
  description: string;
  /** Integer minor units (cents), never a float. */
  priceMinor: number;
  ingredients: string[];
  allergens: Allergen[];
  /** False until the restaurant confirms the list, including "contains none". */
  allergensConfirmed: boolean;
  diets: Diet[];
  available: boolean;
  published: boolean;
  /** The first image is the cover. */
  images: DishImage[];
  approvedModelId: Id | null;
  updatedAt: IsoTime;
  /** Per serving, as the restaurant states it. Null when it says nothing. */
  nutrition?: Nutrition | null;
}
export const NUTRIENTS = ["energyKcal", "proteinG", "carbohydrateG", "fatG"] as const;
export type Nutrition = Record<(typeof NUTRIENTS)[number], number | null>;
export type DishInput = Pick<
  Dish,
  "categoryId" | "name" | "description" | "priceMinor" | "ingredients" | "allergens" | "allergensConfirmed" | "diets" | "available" | "nutrition"
>;

// Capture ------------------------------------------------------------------------------------

export type CaptureStatus = "active" | "paused" | "completed" | "incomplete" | "cancelled";
export interface CaptureSession {
  id: Id;
  dishId: Id;
  status: CaptureStatus;
  acceptedCount: number;
  rejectedCount: number;
  plannedCount: number;
  /** The chosen engine on a real server, or the story in the simulator. */
  scenario: string;
  createdAt: IsoTime;
  updatedAt: IsoTime;
  jobId: Id | null;
  /** The black square of a printed size card beside the plate, as a person measured it. Null or absent when there is no card. */
  sizeCardMm?: number | null;
  /** The most photos its engine takes, also when the capture goes on after a build. */
  maximumPhotos?: number | null;
  /** Each time a person went on after the end, with the build before it. */
  corrections?: { after: Id | null; acceptedCount: number; at: IsoTime }[];
  /** Grows with every change of the accepted photos. */
  stateRevision?: number;
  /** What ended the capture, in the server's words. */
  stop?: { status: OperationalStatus; detail?: string | null } | null;
  /** Who or what ended or paused the capture. Absent for older ones. */
  operationalStatus?: OperationalStatus | null;
}

/** Same values as E06 `Action`. */
export type DecisionAction = "capture" | "retake" | "correct" | "calibrate" | "stop_complete" | "stop_incomplete";
export type ViewpointState = "missing" | "target" | "accepted" | "rejected" | "extra";
export interface Viewpoint {
  id: string;
  /** Null when nothing measured where the phone was. */
  azimuthDeg: number | null;
  elevationDeg: number | null;
  state: ViewpointState;
}
export interface CameraPose {
  azimuthDeg: number;
  elevationDeg: number;
  distanceCm: number;
}
/** Stable codes; the interface owns the wording. */
export type GuidanceCode =
  | "move_left" | "move_right" | "raise" | "lower" | "closer" | "farther" | "hold_still"
  | "improve_light" | "too_blurry" | "capture_back" | "extra_view" | "show_marker" | "tracking_lost"
  | "complete" | "not_enough_views";
export type Level = "ok" | "warn" | "bad" | "unknown";

/** One message from the guidance engine. The interface renders it and decides nothing. */
export interface GuidanceEvent {
  sessionId: Id;
  sequence: number;
  action: DecisionAction;
  code: GuidanceCode;
  pose: Observation<CameraPose>;
  target: (CameraPose & { viewpointId: string }) | null;
  viewpoints: Viewpoint[];
  distance: Level;
  height: Level;
  sharpness: Level;
  light: Level;
  /** Seconds left before an automatic photo, or null when none is due. */
  countdown: number | null;
  /** Outcome of the photo that was just judged. */
  photo: { id: string; viewpointId: string; disposition: "accepted" | "rejected"; code: GuidanceCode | null } | null;
  /** Advice of the E06 research method. Null or absent unless the server was started for it. It decides nothing. */
  experimental?: ExperimentalAdvice | null;
  /** The research decision that may be followed now. Null or absent when the server runs without research. */
  research?: Research | null;
  /** Of the accepted photos. A decision names the state it was made for. */
  stateRevision?: number;
  capturesSha256?: string;
  /** Unix milliseconds of the server when it sent this. */
  serverTime?: number;
}
/** Written by integration/e06/observer.py. Right and left are meant for a person who faces the food. */
export interface ExperimentalAdvice {
  state: "advice" | "no_pose" | "no_advice" | "after_build";
  reason: string | null;
  move: { side: "right" | "left" | "none"; turnDeg: number; height: "higher" | "lower" | "same"; riseDeg: number; apartDeg: number } | null;
}
export type ResearchScore = "unseen" | "volume";
type ScoreTable = { mean: number[]; clips: Record<string, number[]> };
/** The controlled comparison. Every list of values has one entry for each of `counts`. */
export interface ResearchExperiment {
  name: string;
  dataClass: string;
  counts: number[];
  clips: number;
  starts: number;
  scores: Record<ResearchScore, string>;
  /** The `unseen` score of each clip with all of its photos. */
  ceiling: Record<string, number>;
  methods: Record<string, { label: string } & Record<ResearchScore, ScoreTable>>;
  limits: string[];
}
/** The file of integration/e06/dashboard.py, unchanged. Captures and the experiment say different things and stay apart. */
export interface ResearchResults {
  format: "menuar.e06-dashboard.v1";
  pin: string;
  created: IsoTime;
  captures: { id: string; photos: { id: string; knowledge: string }[]; nextPhotoApartDegMedian: Record<string, number> }[];
  experiment: ResearchExperiment | null;
}
export type GuidanceConnection = "connecting" | "live" | "interrupted" | "closed";

// Reconstruction -----------------------------------------------------------------------------

export type JobStatus = "queued" | "running" | "succeeded" | "failed" | "cancelled";
export const JOB_STAGES = ["prepare", "align", "shape", "texture", "verify", "package"] as const;
export type JobStage = (typeof JOB_STAGES)[number];
export type JobErrorCode = "photos_not_linked" | "engine_unavailable" | "out_of_memory" | "geometry_rejected";
/** What the server measured during a build. Null means that it was not measured. */
export interface BuildDiagnostics {
  inputPhotos: number | null;
  registeredPhotos: number | null;
  reprojectionErrorPx: number | null;
  sparsePoints: number | null;
  foregroundPoints: number | null;
  triangles: number | null;
  waitSeconds: number | null;
  engineSeconds: number | null;
  cpuSeconds: number | null;
  peakMemoryBytes: number | null;
}
export interface ReconstructionJob {
  id: Id;
  dishId: Id;
  sessionId: Id;
  attempt: number;
  status: JobStatus;
  stage: JobStage;
  /** 0 to 1 over the whole job, or null when the engine does not measure it. */
  progress: number | null;
  /** `reason` is the engine's own word for it. The app explains the ones it knows and never shows it raw. */
  error: { code: JobErrorCode; retryable: boolean; reason?: string | null } | null;
  modelId: Id | null;
  createdAt: IsoTime;
  finishedAt: IsoTime | null;
  /** Absent in the simulator, which builds nothing. */
  startedAt?: IsoTime | null;
  diagnostics?: BuildDiagnostics | null;
}

export type MetricStatus = "needs_calibration" | "estimated" | "verified";
export type AssetScale = "display_only" | "metric";
export interface ModelMeasurement {
  status: MetricStatus;
  /** Length, width and height in metres. */
  dimensionsM: Observation<[number, number, number]>;
  /** The physical reference that verified the scale, for example a marker sheet. */
  reference: string | null;
  /** How much the sides of the size card differ from each other in the photos, as a share. It says nothing about the food. */
  spread?: number | null;
  /** The length a person measured with a ruler, and how far the card's value is from it, as a share. */
  ruler?: { lengthM: number; difference: number } | null;
}
/**
 * "passed" means that none of the known defects was found. It is no claim about accuracy, and a person still decides.
 * "unverified" means that the check could not decide or never ran.
 */
export interface Verification {
  status: "passed" | "failed" | "unverified";
  reason: string | null;
  reasons: string[];
  warnings: string[];
  checks?: { id: string; status: "passed" | "failed" | "warning" | "unknown"; value: number | null; limit: number | null }[];
}
/** What a reviewer can find wrong, in the order it is asked. Nothing here is detected by the app. */
export const DEFECTS = ["missing_food", "background_contamination", "incorrect_shape", "missing_geometry", "excessive_holes", "floating_fragments", "texture_distortion", "incorrect_scale", "low_visual_quality"] as const;
export type Defect = (typeof DEFECTS)[number];
/** A photo the capture kept. Only the owner may read it. */
export interface CapturePhoto {
  id: Id;
  url: string;
  position: number;
}
export type ReviewStatus = "in_review" | "approved" | "rejected";
export interface ModelVersion {
  id: Id;
  dishId: Id;
  sessionId: Id | null;
  revision: number;
  engine: string;
  review: ReviewStatus;
  reviewNote: string | null;
  /** What the reviewer marked when the model was rejected. */
  defects?: Defect[];
  assets: {
    glbUrl: string;
    glbBytes: number;
    usdzUrl: string | null;
    usdzBytes: number | null;
    posterUrl: string | null;
    scale: AssetScale;
  };
  triangles: number;
  photoCount: number;
  measurement: ModelMeasurement;
  /** The server's geometry check. Absent on servers without one. */
  verification?: Verification | null;
  provenance: "synthetic_demo" | "reconstruction";
  createdAt: IsoTime;
}

// Publishing ---------------------------------------------------------------------------------

export interface PublicationState {
  published: boolean;
  /** Relative path of the public menu. The host comes from configuration. */
  path: string;
  publishedAt: IsoTime | null;
  liveDishCount: number;
}
export type PublishIssue = "no_price" | "no_image" | "allergens_unconfirmed" | "no_model";
export interface PublicDish extends Omit<Dish, "approvedModelId" | "published"> {
  model: ModelVersion | null;
}
export interface PublicMenu {
  restaurant: Restaurant;
  categories: Category[];
  dishes: PublicDish[];
}
