import test from "node:test";
import assert from "node:assert/strict";
import {apiContentFor, API_CATALOG, API_IMAGE} from "../src/api-content.mjs";

test("V1 콘텐츠는 일시 공개 API만 통해 제공", () => {
  const catalog = apiContentFor("v1", API_CATALOG);
  assert.equal(catalog.status, 200);
  assert.deepEqual(JSON.parse(catalog.body), {
    version: "v1",
    items: [{id: "synthetic", title: "합성 카드", href: "https://example.com/project-1", image: API_IMAGE}],
  });
  assert.match(apiContentFor("v1", API_IMAGE).body, /SYNTHETIC-DELETE-CANDIDATE/);
});

test("차단 이후 안전 V2 카탈로그·삭제 이미지 경로에서 과거 데이터 차단", () => {
  const catalog = apiContentFor("v2", API_CATALOG);
  assert.equal(catalog.status, 200);
  assert.deepEqual(JSON.parse(catalog.body).items, []);
  assert.doesNotMatch(catalog.body, /example\.com|SYNTHETIC-DELETE-CANDIDATE/);
  const deleted = apiContentFor("v2", API_IMAGE);
  assert.equal(deleted.status, 404);
  assert.doesNotMatch(deleted.body, /SYNTHETIC-DELETE-CANDIDATE/);
});

test("미승인 버전/경로는 API 응답을 생성하지 않음", () => {
  assert.equal(apiContentFor("blocked", API_CATALOG), null);
  assert.equal(apiContentFor("v1", "/api/other"), null);
  assert.equal(apiContentFor("v2", "/images/card.svg"), null);
});
