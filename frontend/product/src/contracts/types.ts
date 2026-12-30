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
}
export type DishInput = Pick<
  Dish,
  "categoryId" | "name" | "description" | "priceMinor" | "ingredients" | "allergens" | "allergensConfirmed" | "diets" | "available"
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
}

/** Same values as E06 `Action`. */
export type DecisionAction = "capture" | "retake" | "correct" | "calibrate" | "stop_complete" | "stop_incomplete";
export type ViewpointState = "missing" | "target" | "accepted" | "rejected" | "extra";
export interface Viewpoint {
  id: string;
  azimuthDeg: number;
  elevationDeg: number;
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
export type Level = "ok" | "warn" | "bad";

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
}
export type GuidanceConnection = "connecting" | "live" | "interrupted" | "closed";

// Reconstruction -----------------------------------------------------------------------------

export type JobStatus = "queued" | "running" | "succeeded" | "failed" | "cancelled";
export const JOB_STAGES = ["prepare", "align", "shape", "texture", "package"] as const;
export type JobStage = (typeof JOB_STAGES)[number];
export type JobErrorCode = "photos_not_linked" | "engine_unavailable" | "out_of_memory";
export interface ReconstructionJob {
  id: Id;
  dishId: Id;
  sessionId: Id;
  attempt: number;
  status: JobStatus;
  stage: JobStage;
  /** 0 to 1 over the whole job. */
  progress: number;
  /** `reason` is the engine's own word for it. The app explains the ones it knows and never shows it raw. */
  error: { code: JobErrorCode; retryable: boolean; reason?: string | null } | null;
  modelId: Id | null;
  createdAt: IsoTime;
  finishedAt: IsoTime | null;
}

export type MetricStatus = "needs_calibration" | "estimated" | "verified";
export type AssetScale = "display_only" | "metric";
export interface ModelMeasurement {
  status: MetricStatus;
  /** Length, width and height in metres. */
  dimensionsM: Observation<[number, number, number]>;
  /** The physical reference that verified the scale, for example a marker sheet. */
  reference: string | null;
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
