import { UserManager, WebStorageStateStore } from "oidc-client-ts";
let manager: UserManager | undefined;
export async function signIn() {
  const cfg = await fetch("/auth/config").then((r) => r.json());
  if (cfg.demo) return;
  manager = new UserManager({
    authority: cfg.issuer,
    client_id: cfg.client_id,
    scope: cfg.scope,
    response_type: "code",
    redirect_uri: location.origin + "/",
    userStore: new WebStorageStateStore({ store: sessionStorage }),
    automaticSilentRenew: false,
  });
  const q = new URLSearchParams(location.search);
  if (q.has("state") && (q.has("code") || q.has("error"))) {
    await manager.signinRedirectCallback();
    history.replaceState(null, "", "/");
  }
  const u = await manager.getUser();
  if (!u || u.expired) {
    await manager.signinRedirect();
    throw new Error("Redirecting to single sign-on…");
  }
}
export async function api<T>(
  path: string,
  body?: unknown,
  method?: string,
): Promise<T> {
  const user = await manager?.getUser();
  const r = await fetch(path, {
    method: method ?? (body === undefined ? "GET" : "POST"),
    headers: {
      ...(user ? { Authorization: "Bearer " + user.access_token } : {}),
      ...(body !== undefined ? { "Content-Type": "application/json" } : {}),
    },
    body: body === undefined ? undefined : JSON.stringify(body),
    cache: "no-store",
  });
  if (!r.ok) {
    let msg = "Request failed";
    try {
      const j = await r.json();
      msg = typeof j.detail === "string" ? j.detail : "Invalid request";
    } catch {}
    throw new Error(
      r.status === 401 ? "Session expired. Reload to sign in." : msg,
    );
  }
  return r.json();
}
