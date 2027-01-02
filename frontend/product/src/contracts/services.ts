import type { DecisionAnswer, DecisionReport, SheetPose, Experiment, ExperimentRecord } from "./e06";
import type { ResearchResults,
  Account, CapturePhoto, CaptureSession, Category, Defect, Dish, DishImage, DishInput, GuidanceConnection, GuidanceEvent, Id,
  ModelVersion, PublicationState, PublicMenu, ReconstructionJob, Restaurant, RestaurantInput,
} from "./types";

export type ServiceErrorCode = "not_found" | "conflict" | "invalid" | "unauthorized" | "unavailable" | "too_large" | "busy";
export class ServiceError extends Error {
  constructor(readonly code: ServiceErrorCode, readonly field?: string, readonly requestId?: string, readonly reason?: string) {
    super(code);
    this.name = "ServiceError";
  }
}

export interface AccountService {
  current(): Promise<Account | null>;
  signIn(input: { email: string; password: string }): Promise<Account>;
  signUp(input: { name: string; email: string; password: string }): Promise<Account>;
  signOut(): Promise<void>;
  /** Absent in the demo, which has no passwords. */
  changePassword?(input: { current: string; password: string }): Promise<unknown>;
  signOutEverywhere?(): Promise<unknown>;
}
export interface Storage {
  captureBytes: number;
  imageBytes: number;
  modelBytes: number;
  usedBytes: number;
  limitBytes: number;
}
export interface RestaurantService {
  get(): Promise<Restaurant>;
  save(input: RestaurantInput): Promise<Restaurant>;
  /** Stores a picture and makes it the cover. Absent in the demo. */
  addCover?(image: Blob): Promise<Restaurant>;
  storage?(): Promise<Storage>;
}
export interface MenuService {
  categories(): Promise<Category[]>;
  createCategory(name: string): Promise<Category>;
  renameCategory(id: Id, name: string): Promise<Category>;
  /** Fails with `conflict` while dishes still use the category. */
  removeCategory(id: Id): Promise<void>;
  reorderCategories(ids: Id[]): Promise<Category[]>;
}
export interface DishService {
  list(): Promise<Dish[]>;
  get(id: Id): Promise<Dish>;
  create(input: DishInput): Promise<Dish>;
  update(id: Id, input: Partial<DishInput>): Promise<Dish>;
  /** All of them change, or none. */
  updateMany(ids: Id[], change: { available?: boolean; published?: boolean; categoryId?: Id }): Promise<Dish[]>;
  remove(id: Id): Promise<void>;
  addImage(id: Id, image: { blob: Blob; alt: string }): Promise<DishImage>;
  removeImage(id: Id, imageId: Id): Promise<void>;
  setCover(id: Id, imageId: Id): Promise<Dish>;
}
export interface CaptureSessionService {
  list(): Promise<CaptureSession[]>;
  get(id: Id): Promise<CaptureSession>;
  /** `engine` is one of `Features.engines`. `scenario` picks a story in the simulator only. */
  create(input: { dishId: Id; engine?: string; scenario?: string; sizeCardMm?: number }): Promise<CaptureSession>;
  setStatus(id: Id, status: CaptureSession["status"]): Promise<CaptureSession>;
  /** Deletes the capture with its photos, builds and 3D models. Fails with `conflict` while a model is being built. */
  remove(id: Id): Promise<void>;
  /** Stores one photo on the server and returns the new counts. Absent in the simulator, which never reads a frame. */
  addFrame?(id: Id, image: Blob, answers?: FrameAnswer): Promise<CaptureSession>;
  /** Tells the server what became of a research decision on this phone. The server checks it again. */
  report?(id: Id, event: DecisionReport): Promise<DecisionAnswer>;
  /** Takes one accepted photo back while the capture is open. The server keeps the file but uses it no more. `position` comes from `photos`. */
  withdraw?(id: Id, position: number): Promise<CaptureSession>;
  /** Opens an ended capture for more photos. What was built before stays as it is. */
  resume?(id: Id): Promise<CaptureSession>;
  /** Starts or stops the record of an experiment, which needs the person's own agreement. */
  experiment?(id: Id, setup: Experiment): Promise<unknown>;
  records?(id: Id, records: ExperimentRecord[]): Promise<unknown>;
  /** The photos the capture kept, for its owner. Absent in the simulator. */
  photos?(id: Id): Promise<CapturePhoto[]>;
}
/** Where the phone was at that moment, and the research decision that the photo carries out, if any. */
export interface FrameAnswer { decisionId?: string; pose: SheetPose }
/** Commands the interface may send. None of them chooses a viewpoint. */
export type GuidanceCommand =
  | { type: "shutter" }
  | { type: "set_mode"; automatic: boolean }
  | { type: "pause" }
  | { type: "resume" }
  | { type: "accept_light" };
export interface GuidanceChannel {
  send(command: GuidanceCommand): void;
  close(): void;
}
export interface CaptureGuidanceService {
  connect(
    sessionId: Id,
    listener: { event(event: GuidanceEvent): void; connection(state: GuidanceConnection): void },
  ): GuidanceChannel;
}
export interface ReconstructionService {
  list(): Promise<ReconstructionJob[]>;
  get(id: Id): Promise<ReconstructionJob>;
  start(sessionId: Id): Promise<ReconstructionJob>;
  retry(id: Id): Promise<ReconstructionJob>;
  cancel(id: Id): Promise<ReconstructionJob>;
  /** The engines the server knows, its default first, and which of them it can run right now. Absent in the simulator. */
  engines?(): Promise<(EngineOption & { available: boolean })[]>;
}
export interface ModelService {
  list(dishId?: Id): Promise<ModelVersion[]>;
  get(id: Id): Promise<ModelVersion>;
  review(id: Id, decision: { approve: boolean; note?: string; defects?: Defect[] }): Promise<ModelVersion>;
  /** Keeps a picture of the model, shown until the model has loaded. */
  addPoster?(id: Id, picture: Blob): Promise<ModelVersion>;
  /** Sends the food's longest side, measured with a ruler. Only the server decides whether the size is verified. Absent in the demo. */
  measure?(id: Id, lengthM: number): Promise<ModelVersion>;
}
export interface PublishingService {
  state(): Promise<PublicationState>;
  setMenuPublished(published: boolean): Promise<PublicationState>;
  setDishPublished(id: Id, published: boolean): Promise<Dish>;
  /** Public and unauthenticated. Returns only published dishes and approved models. */
  publicMenu(slug: string): Promise<PublicMenu>;
}

/** What the connected server can do today. The interface hides or explains the rest. */
export interface Features {
  /** Engines a capture can ask for, the server's default first. Empty when there is no choice. */
  engines: readonly EngineOption[];
  /** The server takes photos by itself. */
  autoCapture: boolean;
  restaurantCover: boolean;
}
export interface EngineOption {
  id: string;
  /** Photos in a full capture, and the fewest it can build from. */
  photos: number;
  minimum: number;
  /** Photos in each round of the plate, when the engine needs a fixed order. */
  rounds?: readonly number[];
  /** Set when the engine wants one ordered series from a slow walk around the dish. */
  walk?: WalkPlan;
  /** Set when the engine can read a printed card that lies beside the plate. */
  sizeCard?: SizeCard;
}
/** The marker on the card, and the side of its black square as it should be printed. */
export interface SizeCard { markerId: number; sideMm: number }
/** A timer, not guidance: it says nothing about where the camera is. */
export interface WalkPlan { secondsBetweenPhotos: number; longestSide: number }

export interface Services {
  kind: "mock" | "http";
  features: Features;
  account: AccountService;
  restaurant: RestaurantService;
  menu: MenuService;
  dishes: DishService;
  captureSessions: CaptureSessionService;
  guidance: CaptureGuidanceService;
  reconstruction: ReconstructionService;
  models: ModelService;
  publishing: PublishingService;
  /** Results of the research comparison. The server answers `not_found` unless it was started for them. Absent in the demo. */
  research?: { e06(): Promise<ResearchResults> };
  /** Demo only: the sample shown where a phone camera would be. Absent with a real backend. */
  simulator?: { previewModel(dish: Dish): ModelVersion };
}
