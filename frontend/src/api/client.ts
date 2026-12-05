// Client HTTP minimale verso il backend locale. Gli errori del backend hanno la forma {detail: string}.

/** Un server avviato prima di un aggiornamento non conosce le nuove funzioni (405/404 su /api). */
export const OUTDATED_SERVER =
  "Funzione non disponibile sul server in esecuzione: Planner è stato aggiornato ma il server è ancora quello vecchio. " +
  "Chiudere la finestra di Planner e riavviarlo.";

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

async function request<T>(method: string, url: string, body?: unknown): Promise<T> {
  let res: Response;
  try {
    res = await fetch(url, {
      method,
      headers: body !== undefined ? { "Content-Type": "application/json" } : undefined,
      body: body !== undefined ? JSON.stringify(body) : undefined,
    });
  } catch {
    throw new ApiError(0, "Impossibile contattare il server locale. Verificare che l'applicazione sia avviata.");
  }
  if (res.status === 204) return undefined as T;
  const text = await res.text();
  let data: unknown = null;
  if (text) {
    try {
      data = JSON.parse(text);
    } catch {
      data = text;
    }
  }
  if (!res.ok) {
    const detail =
      data && typeof data === "object" && "detail" in data && typeof (data as { detail: unknown }).detail === "string"
        ? (data as { detail: string }).detail
        : `Errore ${res.status}`;
    throw new ApiError(res.status, res.status === 405 ? OUTDATED_SERVER : detail);
  }
  return data as T;
}

/** POST che restituisce un file (es. esportazioni): ritorna contenuto e nome dal Content-Disposition. */
async function download(url: string, body: unknown): Promise<{ blob: Blob; filename: string }> {
  let res: Response;
  try {
    res = await fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  } catch {
    throw new ApiError(0, "Impossibile contattare il server locale. Verificare che l'applicazione sia avviata.");
  }
  if (!res.ok) {
    let detail = `Errore ${res.status}`;
    try {
      const data = await res.json();
      if (typeof data?.detail === "string") detail = data.detail;
    } catch {
      /* risposta non JSON */
    }
    throw new ApiError(res.status, res.status === 405 ? OUTDATED_SERVER : detail);
  }
  const cd = res.headers.get("Content-Disposition") ?? "";
  const m = /filename\*=UTF-8''([^;]+)/.exec(cd) ?? /filename="([^"]+)"/.exec(cd);
  const filename = m ? decodeURIComponent(m[1]) : "esportazione";
  return { blob: await res.blob(), filename };
}

/** Avvia il salvataggio di un file nel browser (cartella Download). */
export function saveBlob(blob: Blob, filename: string): void {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 10_000);
}

export const api = {
  download,
  get: <T>(url: string) => request<T>("GET", url),
  post: <T>(url: string, body?: unknown) => request<T>("POST", url, body ?? {}),
  patch: <T>(url: string, body: unknown) => request<T>("PATCH", url, body),
  put: <T>(url: string, body: unknown) => request<T>("PUT", url, body),
  del: <T>(url: string) => request<T>("DELETE", url),
};

export function qs(params: Record<string, string | number | boolean | string[] | null | undefined>): string {
  const sp = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) {
    if (v === null || v === undefined || v === "") continue;
    if (Array.isArray(v)) v.forEach((x) => sp.append(k, x));
    else sp.set(k, String(v));
  }
  const s = sp.toString();
  return s ? `?${s}` : "";
}
