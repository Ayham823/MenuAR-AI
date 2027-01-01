import { ServiceError, type EngineOption, type Services } from "../contracts/services";
import type { Account, CaptureSession } from "../contracts/types";
import { t } from "../i18n";

/**
 * Direct capture: one address that opens on the camera, for tests on a phone. The browser gets a workspace of its own
 * that nobody has to fill in, so its photos stay as private as those of any other account.
 * Only in a build made with VITE_DIRECT_CAPTURE=1.
 */

/** The sign-in is made up here and used for nothing else. It is kept because a sign-in ends after some hours, and the captures must stay in reach. */
const KEY = "menuar.direct";
interface Pass { email: string; password: string }

const random = () => Array.from(crypto.getRandomValues(new Uint8Array(20)), (byte) => byte.toString(16).padStart(2, "0")).join("");
function kept(): Pass | null {
  try {
    const pass = JSON.parse(localStorage.getItem(KEY) ?? "null") as Partial<Pass> | null;
    return typeof pass?.email === "string" && typeof pass.password === "string" ? { email: pass.email, password: pass.password } : null;
  } catch { return null; }
}

/** Whoever is signed in stays signed in. Otherwise this browser's own workspace opens again. Makes nothing new. */
export async function returnTo(services: Services): Promise<Account | null> {
  const now = await services.account.current(), pass = now ? null : kept();
  if (!pass) return now;
  try { return await services.account.signIn(pass); } catch (error) {
    if (error instanceof ServiceError && error.code === "unauthorized") return null; // The server no longer knows it, for example after its data was cleared.
    throw error;
  }
}

/** `/start` leads to the walk, and `/start?guided` to the photos that research guides with the printed sheet. Nobody has to choose an engine. */
export const engineFor = <T extends EngineOption>(engines: readonly T[], guided: boolean) => engines.find((item) => (guided ? !item.walk && !item.rounds : item.walk) && (item as { available?: boolean }).available !== false);

/** A capture that is ready for photos. An empty one from before is used again. */
export async function beginCapture(services: Services, guided = false): Promise<CaptureSession> {
  if (!(await returnTo(services))) {
    const pass: Pass = { email: `${random()}@capture.invalid`, password: random() };
    await services.account.signUp({ name: t("direct.title"), ...pass });
    try { localStorage.setItem(KEY, JSON.stringify(pass)); } catch { /* A private window: the workspace lasts as long as the sign-in. */ }
  }
  const engines = await services.reconstruction.engines?.(), engine = engines && engineFor(engines, guided);
  if (engines && !engine) throw new ServiceError("unavailable", "engine");
  const name = t("direct.dish"), dishes = await services.dishes.list();
  let dish = dishes.find((item) => item.name === name);
  if (!dish) {
    const category = (await services.menu.categories()).find((item) => item.name === name) ?? await services.menu.createCategory(name);
    dish = await services.dishes.create({ categoryId: category.id, name, description: "", priceMinor: 0, ingredients: [], allergens: [], allergensConfirmed: false, diets: [], available: true, nutrition: null });
  }
  const empty = (await services.captureSessions.list()).find((item) => item.dishId === dish.id && (item.status === "active" || item.status === "paused") && item.acceptedCount === 0 && (!engine || item.scenario === engine.id));
  return empty ?? services.captureSessions.create({ dishId: dish.id, ...(engine ? { engine: engine.id } : { scenario: "smooth" }) });
}
