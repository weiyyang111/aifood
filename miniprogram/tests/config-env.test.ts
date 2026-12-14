import assert from "node:assert/strict";
import test from "node:test";
import { API_BASE_URLS, resolveApiBaseUrl } from "../services/config";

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
