import assert from "node:assert/strict";
import test from "node:test";
import {
  API_BASE_URLS,
  CLOUDRUN_CONFIG,
  CloudRunConfig,
  resolveApiBaseUrl,
  shouldUseCloudContainer,
} from "../services/config";

test("resolveApiBaseUrl returns configured endpoint for develop, trial, and release", () => {
  assert.equal(resolveApiBaseUrl("develop"), API_BASE_URLS.develop);
  assert.equal(resolveApiBaseUrl("trial"), API_BASE_URLS.trial);
  assert.equal(resolveApiBaseUrl("release"), API_BASE_URLS.release);
});

test("resolveApiBaseUrl allows valid override in develop/trial and trims trailing slashes", () => {
  assert.equal(
    resolveApiBaseUrl("develop", "http://192.168.1.25:8000/api/v1///"),
    "http://192.168.1.25:8000/api/v1"
  );
  assert.equal(
    resolveApiBaseUrl("trial", "https://staging.example.com/api/v1/"),
    "https://staging.example.com/api/v1"
  );
  // Invalid schemes are ignored safely
  assert.equal(resolveApiBaseUrl("develop", "ftp://invalid.local"), API_BASE_URLS.develop);
});

test("resolveApiBaseUrl strictly ignores overrideUrl in release environment", () => {
  assert.equal(
    resolveApiBaseUrl("release", "http://127.0.0.1:8000/api/v1"),
    API_BASE_URLS.release
  );
  assert.equal(
    resolveApiBaseUrl("release", "https://evil.example.com/api/v1"),
    API_BASE_URLS.release
  );
});

test("shouldUseCloudContainer routes trial/release to CloudRun only when envId is configured and not overridden", () => {
  const emptyCfg: CloudRunConfig = {
    enabledEnvs: ["trial", "release"],
    envId: "",
    serviceName: "aifood-backend",
  };
  assert.equal(shouldUseCloudContainer("trial", null, emptyCfg), false);

  const activeCfg: CloudRunConfig = {
    enabledEnvs: ["trial", "release"],
    envId: "prod-2gxyz888",
    serviceName: "aifood-backend",
  };
  assert.equal(shouldUseCloudContainer("develop", null, activeCfg), false);
  assert.equal(shouldUseCloudContainer("trial", null, activeCfg), true);
  assert.equal(shouldUseCloudContainer("release", null, activeCfg), true);
  // trial respects local HTTP override; release always enforces CloudContainer when enabled
  assert.equal(shouldUseCloudContainer("trial", "http://192.168.1.10:8000/api/v1", activeCfg), false);
  assert.equal(shouldUseCloudContainer("release", "http://192.168.1.10:8000/api/v1", activeCfg), true);
});

test("default CLOUDRUN_CONFIG binds production CloudRun envId for trial and release only", () => {
  assert.equal(CLOUDRUN_CONFIG.envId, "prod-d3gap3kqq92afbf0d");
  assert.equal(shouldUseCloudContainer("develop"), false);
  assert.equal(shouldUseCloudContainer("trial"), true);
  assert.equal(shouldUseCloudContainer("release"), true);
});
