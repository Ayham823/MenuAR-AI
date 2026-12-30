import { ServiceError, type Services } from "../../contracts/services";
import { JOB_STAGES, type Account, type CaptureSession, type Dish, type Id, type ReconstructionJob } from "../../contracts/types";
import { publishIssues } from "../../lib/rules";
import { slugify } from "../../lib/format";
import { mockGuidance, PLAN } from "./guidance";
import { blank, demoModel, sampleFor, seed, type DemoState } from "./seed";
import { find, MockStore, newId } from "./store";

const JOB_MS = 20_000;
const now = () => new Date().toISOString();

/** Move running jobs forward from their start time, so progress survives a page reload. */
export function advanceJobs(store: MockStore, time = Date.now()) {
  if (!store.data.jobs.some((job) => job.status === "queued" || job.status === "running")) return;
  store.change((draft) => {
    for (const job of draft.jobs) {
      if (job.status !== "queued" && job.status !== "running") continue;
      const done = ((time - Date.parse(job.createdAt)) * store.options.speed) / JOB_MS;
      job.status = done < 0.06 ? "queued" : "running";
      job.progress = Math.min(1, Math.max(0, done));
      job.stage = JOB_STAGES[Math.min(JOB_STAGES.length - 1, Math.floor(job.progress * JOB_STAGES.length))]!;
      const session = draft.sessions.find((item) => item.id === job.sessionId);
      if (session?.scenario === "sparse" && job.progress >= 0.32) {
        Object.assign(job, { status: "failed", stage: "align", progress: 0.32, error: { code: "photos_not_linked", retryable: false }, finishedAt: now() });
      } else if (session?.scenario === "offline" && job.attempt === 1 && job.progress >= 0.55) {
        Object.assign(job, { status: "failed", stage: "shape", progress: 0.55, error: { code: "engine_unavailable", retryable: true }, finishedAt: now() });
      } else if (job.progress >= 1) {
        const dish = draft.dishes.find((item) => item.id === job.dishId);
        if (!dish) { job.status = "cancelled"; continue; }
        const revision = Math.max(0, ...draft.models.filter((m) => m.dishId === dish.id).map((m) => m.revision)) + 1;
        const model = demoModel(sampleFor(dish), { id: newId(), dishId: dish.id, sessionId: job.sessionId, revision, review: "in_review", reviewNote: null, createdAt: now(), photoCount: session?.acceptedCount ?? 0 });
        draft.models.push(model);
        Object.assign(job, { status: "succeeded", modelId: model.id, finishedAt: now() });
      }
    }
  });
}

const readImage = (blob: Blob) => new Promise<string>((resolve, reject) => {
  const reader = new FileReader();
  reader.onload = () => resolve(String(reader.result));
  reader.onerror = () => reject(new ServiceError("invalid", "image"));
  reader.readAsDataURL(blob);
});

export function createMockServices(store = new MockStore()): Services & { store: MockStore } {
  const call = store.call.bind(store);
  const editDish = (id: Id, edit: (dish: Dish, draft: DemoState) => void) => store.change((draft) => {
    const dish = find(draft.dishes, id);
    edit(dish, draft);
    dish.updatedAt = now();
    return dish;
  });
  const startJob = (session: CaptureSession, attempt: number) => store.change((draft) => {
    const job: ReconstructionJob = { id: newId(), dishId: session.dishId, sessionId: session.id, attempt, status: "queued", stage: "prepare", progress: 0, error: null, modelId: null, createdAt: now(), finishedAt: null };
    draft.jobs.push(job);
    find(draft.sessions, session.id).jobId = job.id;
    return job;
  });
  const publication = () => ({
    published: store.data.menuPublishedAt !== null,
    path: `m/${store.data.restaurant.slug}`,
    publishedAt: store.data.menuPublishedAt,
    liveDishCount: store.data.dishes.filter((dish) => dish.published).length,
  });

  return {
    kind: "mock",
    features: { engines: [], autoCapture: true, detailedProgress: true, restaurantCover: true },
    store,
    account: {
      current: () => call("account.current", () => store.data.account),
      // The demo accepts any password and never stores one.
      signIn: ({ email }) => call("account.signIn", () => {
        const known = store.data.accounts.find((item) => item.email === email);
        const account: Account = known ?? { id: newId(), name: "Demo owner", email, restaurantId: seed().restaurant.id };
        if (!known && store.data.accounts.length) store.replace(seed());
        return store.change((draft) => (draft.account = account));
      }),
      signUp: ({ name, email }) => call("account.signUp", () => {
        const account: Account = { id: newId(), name, email, restaurantId: null };
        store.replace(blank(account));
        return account;
      }),
      signOut: () => call("account.signOut", () => { store.change((draft) => { draft.account = null; }); }),
    },
    restaurant: {
      get: () => call("restaurant.get", () => store.data.restaurant),
      save: (input) => call("restaurant.save", () => store.change((draft) => {
        if (!input.name.trim()) throw new ServiceError("invalid", "name");
        const slug = slugify(input.slug || input.name);
        if (!slug) throw new ServiceError("invalid", "slug");
        if (draft.account) draft.account.restaurantId = draft.restaurant.id;
        return (draft.restaurant = { ...draft.restaurant, ...input, slug, onboarded: true });
      })),
    },
    menu: {
      categories: () => call("menu.categories", () => [...store.data.categories].sort((a, b) => a.position - b.position)),
      createCategory: (name) => call("menu.createCategory", () => store.change((draft) => {
        if (draft.categories.some((c) => c.name.toLowerCase() === name.trim().toLowerCase())) throw new ServiceError("conflict", "name");
        const category = { id: newId(), name: name.trim(), position: draft.categories.length };
        draft.categories.push(category);
        return category;
      })),
      renameCategory: (id, name) => call("menu.renameCategory", () => store.change((draft) => {
        if (draft.categories.some((c) => c.id !== id && c.name.toLowerCase() === name.trim().toLowerCase())) throw new ServiceError("conflict", "name");
        const category = find(draft.categories, id);
        category.name = name.trim();
        return category;
      })),
      removeCategory: (id) => call("menu.removeCategory", () => store.change((draft) => {
        if (draft.dishes.some((dish) => dish.categoryId === id)) throw new ServiceError("conflict");
        draft.categories = draft.categories.filter((c) => c.id !== id).map((c, position) => ({ ...c, position }));
      })),
      reorderCategories: (ids) => call("menu.reorderCategories", () => store.change((draft) => {
        draft.categories = ids.map((id, position) => ({ ...find(draft.categories, id), position }));
        return draft.categories;
      })),
    },
    dishes: {
      list: () => call("dishes.list", () => [...store.data.dishes]),
      get: (id) => call("dishes.get", () => find(store.data.dishes, id)),
      create: (input) => call("dishes.create", () => store.change((draft) => {
        find(draft.categories, input.categoryId);
        const dish: Dish = { ...input, id: newId(), published: false, images: [], approvedModelId: null, updatedAt: now() };
        draft.dishes.push(dish);
        return dish;
      })),
      update: (id, input) => call("dishes.update", () => editDish(id, (dish) => { Object.assign(dish, input); })),
      updateMany: (ids, { available, published, categoryId }) => call("dishes.updateMany", () => store.change((draft) => {
        const dishes = ids.map((id) => find(draft.dishes, id));
        if (categoryId !== undefined) find(draft.categories, categoryId);
        if (published && dishes.some((dish) => publishIssues(dish).some((issue) => issue.blocking))) throw new ServiceError("conflict");
        for (const dish of dishes) Object.assign(dish, available === undefined ? {} : { available }, published === undefined ? {} : { published }, categoryId === undefined ? {} : { categoryId }, { updatedAt: now() });
        return dishes;
      })),
      remove: (id) => call("dishes.remove", () => { store.change((draft) => {
        draft.dishes = draft.dishes.filter((dish) => dish.id !== id);
        draft.models = draft.models.filter((model) => model.dishId !== id);
        draft.jobs = draft.jobs.filter((job) => job.dishId !== id);
        draft.sessions = draft.sessions.filter((session) => session.dishId !== id);
      }); }),
      addImage: async (id, { blob, alt }) => {
        const url = await readImage(blob);
        return call("dishes.addImage", () => {
          const image = { id: newId(), url, alt, source: "restaurant_upload" as const };
          editDish(id, (dish) => { dish.images.push(image); });
          return image;
        });
      },
      removeImage: (id, imageId) => call("dishes.removeImage", () => { editDish(id, (dish) => { dish.images = dish.images.filter((image) => image.id !== imageId); }); }),
      setCover: (id, imageId) => call("dishes.setCover", () => editDish(id, (dish) => { dish.images.sort((a, b) => Number(b.id === imageId) - Number(a.id === imageId)); })),
    },
    captureSessions: {
      list: () => call("captureSessions.list", () => [...store.data.sessions].sort((a, b) => b.createdAt.localeCompare(a.createdAt))),
      get: (id) => call("captureSessions.get", () => find(store.data.sessions, id)),
      create: ({ dishId, scenario = "smooth" }) => call("captureSessions.create", () => store.change((draft) => {
        find(draft.dishes, dishId);
        const session: CaptureSession = { id: newId(), dishId, status: "active", acceptedCount: 0, rejectedCount: 0, plannedCount: PLAN.length, scenario, createdAt: now(), updatedAt: now(), jobId: null };
        draft.sessions.push(session);
        return session;
      })),
      setStatus: (id, status) => call("captureSessions.setStatus", () => store.change((draft) => {
        const session = find(draft.sessions, id);
        session.status = status;
        session.updatedAt = now();
        return session;
      })),
      remove: (id) => call("captureSessions.remove", () => { store.change((draft) => {
        find(draft.sessions, id);
        if (draft.jobs.some((job) => job.status === "queued" || job.status === "running")) throw new ServiceError("conflict");
        const gone = new Set(draft.models.filter((model) => model.sessionId === id).map((model) => model.id));
        for (const dish of draft.dishes) if (dish.approvedModelId && gone.has(dish.approvedModelId)) dish.approvedModelId = null;
        draft.models = draft.models.filter((model) => !gone.has(model.id));
        draft.jobs = draft.jobs.filter((job) => job.sessionId !== id);
        draft.sessions = draft.sessions.filter((session) => session.id !== id);
      }); }),
    },
    guidance: mockGuidance(store),
    simulator: { previewModel: (dish) => demoModel(sampleFor(dish), { id: "preview", dishId: dish.id, sessionId: null, revision: 0, review: "in_review", reviewNote: null, createdAt: now(), photoCount: 0 }) },
    reconstruction: {
      list: () => call("reconstruction.list", () => { advanceJobs(store); return [...store.data.jobs].sort((a, b) => b.createdAt.localeCompare(a.createdAt)); }),
      get: (id) => call("reconstruction.get", () => { advanceJobs(store); return find(store.data.jobs, id); }),
      start: (sessionId) => call("reconstruction.start", () => {
        const session = find(store.data.sessions, sessionId);
        if (session.acceptedCount === 0) throw new ServiceError("conflict");
        return startJob(session, 1);
      }),
      retry: (id) => call("reconstruction.retry", () => {
        const job = find(store.data.jobs, id);
        if (job.status !== "cancelled" && !(job.status === "failed" && job.error?.retryable)) throw new ServiceError("conflict");
        return startJob(find(store.data.sessions, job.sessionId), job.attempt + 1);
      }),
      cancel: (id) => call("reconstruction.cancel", () => store.change((draft) => {
        const job = find(draft.jobs, id);
        if (job.status !== "queued" && job.status !== "running") throw new ServiceError("conflict");
        return Object.assign(job, { status: "cancelled", finishedAt: now() });
      })),
    },
    models: {
      list: (dishId) => call("models.list", () => { advanceJobs(store); return store.data.models.filter((m) => !dishId || m.dishId === dishId).sort((a, b) => b.createdAt.localeCompare(a.createdAt)); }),
      get: (id) => call("models.get", () => find(store.data.models, id)),
      review: (id, { approve, note, defects }) => call("models.review", () => store.change((draft) => {
        const model = find(draft.models, id), dish = find(draft.dishes, model.dishId);
        model.review = approve ? "approved" : "rejected";
        model.reviewNote = note?.trim() || null;
        model.defects = defects ?? [];
        if (approve) dish.approvedModelId = model.id;
        else if (dish.approvedModelId === model.id) dish.approvedModelId = null;
        return model;
      })),
    },
    publishing: {
      state: () => call("publishing.state", publication),
      setMenuPublished: (published) => call("publishing.setMenuPublished", () => {
        store.change((draft) => {
          if (published && !draft.dishes.some((dish) => dish.published)) throw new ServiceError("conflict");
          draft.menuPublishedAt = published ? now() : null;
        });
        return publication();
      }),
      setDishPublished: (id, published) => call("publishing.setDishPublished", () => {
        if (published && publishIssues(find(store.data.dishes, id)).some((issue) => issue.blocking)) throw new ServiceError("conflict");
        return editDish(id, (dish) => { dish.published = published; });
      }),
      publicMenu: (slug) => call("publishing.publicMenu", () => {
        const { restaurant, categories, dishes, models, menuPublishedAt } = store.data;
        if (!menuPublishedAt || restaurant.slug !== slug) throw new ServiceError("not_found");
        const live = dishes.filter((dish) => dish.published).map(({ approvedModelId, published: _published, ...dish }) => ({
          ...dish, model: models.find((m) => m.id === approvedModelId && m.review === "approved") ?? null,
        }));
        return { restaurant, categories: categories.filter((c) => live.some((d) => d.categoryId === c.id)).sort((a, b) => a.position - b.position), dishes: live };
      }),
    },
  };
}
