import type { ApiErrorBody } from "@/lib/types";

export class ApiClientError extends Error {
  public readonly status: number;
  public readonly code: string;
  public readonly requestId?: string;
  public readonly details?: unknown[];

  constructor(
    message: string,
    status: number,
    code = "UNKNOWN_ERROR",
    requestId?: string,
    details?: unknown[],
  ) {
    super(message);
    this.name = "ApiClientError";
    this.status = status;
    this.code = code;
    this.requestId = requestId;
    this.details = details;
  }
}

function isApiErrorBody(value: unknown): value is ApiErrorBody {
  if (typeof value !== "object" || value === null) return false;
  if (!("error" in value)) return false;
  const err = (value as Record<string, unknown>).error;
  if (typeof err !== "object" || err === null) return false;
  return typeof (err as Record<string, unknown>).message === "string";
}

function getDefaultErrorMessage(status: number): string {
  if (status === 401) return "Oturumunuz sona erdi. Lütfen tekrar giriş yapın.";
  if (status === 403) return "Bu işlem için gerekli yetki veya açık rıza bulunmuyor.";
  if (status === 404) return "İstenen kayıt bulunamadı.";
  if (status === 422) return "Girilen bilgileri kontrol edin ve tekrar deneyin.";
  if (status === 429) return "Çok fazla istek gönderildi. Lütfen kısa süre bekleyin.";
  if (status === 503) return "Sunucu servisine şu anda ulaşılamıyor. Lütfen tekrar deneyin.";
  return "İşlem sırasında beklenmeyen bir hata oluştu.";
}

export async function apiFetch<T>(
  path: string,
  options: RequestInit = {},
): Promise<T> {
  const normalizedPath = path.startsWith("/api/v1")
    ? path
    : `/api/v1${path.startsWith("/") ? path : `/${path}`}`;

  const headers = new Headers(options.headers);
  const isFormData = typeof FormData !== "undefined" && options.body instanceof FormData;
  if (!isFormData && options.body && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  const response = await fetch(normalizedPath, {
    ...options,
    headers,
    credentials: "same-origin",
    cache: options.cache ?? "no-store",
  });

  if (response.status === 204) {
    return undefined as T;
  }

  const contentType = response.headers.get("content-type") ?? "";
  const isJson = contentType.includes("application/json");

  if (!response.ok) {
    if (isJson) {
      const errData: unknown = await response.json().catch(() => null);
      if (isApiErrorBody(errData)) {
        throw new ApiClientError(
          errData.error.message,
          response.status,
          errData.error.code,
          errData.error.request_id,
          errData.error.details,
        );
      }
      if (
        typeof errData === "object" &&
        errData !== null &&
        "detail" in errData &&
        typeof (errData as Record<string, unknown>).detail === "string"
      ) {
        throw new ApiClientError(
          String((errData as Record<string, unknown>).detail),
          response.status,
          "REQUEST_ERROR",
        );
      }
    }
    throw new ApiClientError(getDefaultErrorMessage(response.status), response.status);
  }

  if (isJson) {
    return (await response.json()) as T;
  }

  return (await response.text()) as T;
}

export function extractArray<T>(payload: unknown, keys: string[] = ["items", "data"]): T[] {
  if (Array.isArray(payload)) {
    return payload as T[];
  }
  if (typeof payload === "object" && payload !== null) {
    const obj = payload as Record<string, unknown>;
    for (const key of keys) {
      if (Array.isArray(obj[key])) {
        return obj[key] as T[];
      }
    }
  }
  return [];
}

export function getErrorMessage(error: unknown): string {
  if (error instanceof ApiClientError) {
    return error.message;
  }
  if (error instanceof Error && error.message) {
    return error.message;
  }
  return "İşlem gerçekleştirilemedi. Lütfen tekrar deneyin.";
}
