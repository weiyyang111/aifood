import { ERR_CODES, getApiBaseUrl, STORAGE_KEYS } from "./config";

export interface ApiEnvelope<T> {
  code: number;
  message: string;
  data: T;
  request_id: string;
}

export class ApiError extends Error {
  readonly isApiError = true;
  code: number;
  httpStatus: number;
  data: unknown;
  requestId: string;

  constructor(
    code: number,
    message: string,
    httpStatus = 400,
    data: unknown = null,
    requestId = ""
  ) {
    super(message);
    Object.setPrototypeOf(this, ApiError.prototype);
    this.name = "ApiError";
    this.code = code;
    this.httpStatus = httpStatus;
    this.data = data;
    this.requestId = requestId;
  }
}

export function isApiError(err: unknown): err is ApiError {
  return (
    err instanceof ApiError ||
    (typeof err === "object" &&
      err !== null &&
      ((err as { isApiError?: boolean }).isApiError === true ||
        (err as { name?: string }).name === "ApiError") &&
      typeof (err as { code?: unknown }).code === "number")
  );
}

export interface RequestOptions {
  url: string;
  method?: "GET" | "POST" | "PUT" | "DELETE";
  data?: Record<string, unknown>;
  skipAuthRetry?: boolean;
  timeout?: number;
}

type ReloginFn = () => Promise<string>;

let reloginHandler: ReloginFn | null = null;
let refreshPromise: Promise<string> | null = null;

export function setReloginHandler(fn: ReloginFn): void {
  reloginHandler = fn;
}

function getFreshToken(): Promise<string> {
  if (!reloginHandler) {
    return Promise.reject(new ApiError(ERR_CODES.UNAUTHORIZED, "未注册登录处理器", 401));
  }
  if (!refreshPromise) {
    refreshPromise = reloginHandler().finally(() => {
      refreshPromise = null;
    });
  }
  return refreshPromise;
}

function rawWxRequest<T>(options: RequestOptions, token: string): Promise<ApiEnvelope<T>> {
  const baseUrl = getApiBaseUrl();
  const fullUrl = options.url.startsWith("http")
    ? options.url
    : `${baseUrl}${options.url.startsWith("/") ? "" : "/"}${options.url}`;

  const headers: Record<string, string> = {
    "Content-Type": "application/json",
  };
  if (token) {
    headers.Authorization = `Bearer ${token}`;
  }

  return new Promise((resolve, reject) => {
    wx.request({
      url: fullUrl,
      method: options.method || "GET",
      data: options.data,
      header: headers,
      timeout: options.timeout ?? 15000,
      success(res) {
        const body = res.data as Partial<ApiEnvelope<T>> | undefined;
        const code = typeof body?.code === "number" ? body.code : res.statusCode >= 400 ? res.statusCode : 0;
        const msg = body?.message || (res.statusCode >= 400 ? "请求失败" : "ok");
        const reqId = body?.request_id || "";

        if (res.statusCode === 401 || code === ERR_CODES.UNAUTHORIZED) {
          reject(new ApiError(ERR_CODES.UNAUTHORIZED, msg, 401, body?.data ?? null, reqId));
          return;
        }
        if (res.statusCode >= 400 || code !== 0) {
          reject(new ApiError(code, msg, res.statusCode, body?.data ?? null, reqId));
          return;
        }
        resolve({
          code: 0,
          message: msg,
          data: body?.data as T,
          request_id: reqId,
        });
      },
      fail(err) {
        const rawMsg = err.errMsg || "";
        const friendly = rawMsg.toLowerCase().includes("timeout")
          ? "请求超时，请稍后重试（AI 推理耗时较长或后端未响应）"
          : rawMsg || "网络请求失败，请检查后端服务是否启动";
        reject(new ApiError(-1, friendly, 0));
      },
    });
  });
}

export async function request<T>(options: RequestOptions): Promise<T> {
  const token = String(wx.getStorageSync(STORAGE_KEYS.ACCESS_TOKEN) || "");
  try {
    const res = await rawWxRequest<T>(options, token);
    return res.data;
  } catch (err) {
    if (
      isApiError(err) &&
      err.code === ERR_CODES.UNAUTHORIZED &&
      !options.skipAuthRetry &&
      reloginHandler
    ) {
      const freshToken = await getFreshToken();
      const retryRes = await rawWxRequest<T>(options, freshToken);
      return retryRes.data;
    }
    throw err;
  }
}
