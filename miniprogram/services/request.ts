import {
  CLOUDRUN_CONFIG,
  detectEnvVersion,
  ERR_CODES,
  getApiBaseUrl,
  shouldUseCloudContainer,
  STORAGE_KEYS,
} from "./config";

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

function handleRawResponse<T>(
  statusCode: number,
  rawData: unknown,
  resolve: (val: ApiEnvelope<T>) => void,
  reject: (err: ApiError) => void
): void {
  const body = rawData as Partial<ApiEnvelope<T>> | undefined;
  const code = typeof body?.code === "number" ? body.code : statusCode >= 400 ? statusCode : 0;
  const msg = body?.message || (statusCode >= 400 ? "请求失败" : "ok");
  const reqId = body?.request_id || "";

  if (statusCode === 401 || code === ERR_CODES.UNAUTHORIZED) {
    reject(new ApiError(ERR_CODES.UNAUTHORIZED, msg, 401, body?.data ?? null, reqId));
    return;
  }
  if (statusCode >= 400 || code !== 0) {
    reject(new ApiError(code, msg, statusCode, body?.data ?? null, reqId));
    return;
  }
  resolve({
    code: 0,
    message: msg,
    data: body?.data as T,
    request_id: reqId,
  });
}

function buildFriendlyFailError(errMsg?: string): ApiError {
  const rawMsg = errMsg || "";
  const friendly = rawMsg.toLowerCase().includes("timeout")
    ? "请求超时，请稍后重试（AI 推理耗时较长或后端未响应）"
    : rawMsg || "网络请求失败，请检查后端服务是否启动";
  return new ApiError(-1, friendly, 0);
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
        handleRawResponse(res.statusCode, res.data, resolve, reject);
      },
      fail(err) {
        reject(buildFriendlyFailError(err.errMsg));
      },
    });
  });
}

function rawWxCloudContainerRequest<T>(options: RequestOptions, token: string): Promise<ApiEnvelope<T>> {
  const rawPath = options.url.startsWith("/") ? options.url : `/${options.url}`;
  const path =
    rawPath.startsWith("/api/") || rawPath === "/health" ? rawPath : `/api/v1${rawPath}`;

  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    "X-WX-SERVICE": CLOUDRUN_CONFIG.serviceName.trim(),
  };
  if (token) {
    headers.Authorization = `Bearer ${token}`;
  }

  return new Promise((resolve, reject) => {
    wx.cloud.callContainer({
      config: { env: CLOUDRUN_CONFIG.envId.trim() },
      path,
      method: options.method || "GET",
      data: options.data,
      header: headers,
      timeout: options.timeout ?? 15000,
      success(res) {
        handleRawResponse(res.statusCode, res.data, resolve, reject);
      },
      fail(err) {
        reject(buildFriendlyFailError(err.errMsg));
      },
    });
  });
}

function dispatchRequest<T>(options: RequestOptions, token: string): Promise<ApiEnvelope<T>> {
  if (!options.url.startsWith("http")) {
    const env = detectEnvVersion();
    const rawOverride =
      env === "release" ? null : (wx.getStorageSync(STORAGE_KEYS.API_BASE_OVERRIDE) as string | undefined);
    if (
      shouldUseCloudContainer(env, rawOverride, CLOUDRUN_CONFIG) &&
      typeof wx !== "undefined" &&
      typeof wx.cloud?.callContainer === "function"
    ) {
      return rawWxCloudContainerRequest<T>(options, token);
    }
  }
  return rawWxRequest<T>(options, token);
}

export async function request<T>(options: RequestOptions): Promise<T> {
  const token = String(wx.getStorageSync(STORAGE_KEYS.ACCESS_TOKEN) || "");
  try {
    const res = await dispatchRequest<T>(options, token);
    return res.data;
  } catch (err) {
    if (
      isApiError(err) &&
      err.code === ERR_CODES.UNAUTHORIZED &&
      !options.skipAuthRetry &&
      reloginHandler
    ) {
      const freshToken = await getFreshToken();
      const retryRes = await dispatchRequest<T>(options, freshToken);
      return retryRes.data;
    }
    throw err;
  }
}
