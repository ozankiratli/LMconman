// Tests of the page's addresses, run with Node's own test runner:
//
//     node --test tests/web/

import assert from "node:assert/strict";
import { test } from "node:test";

import { conversationOf, failedOf, panelOf, route } from "../../lmconman/web/js/routes.js";

test("each view is named after the #", () => {
  assert.equal(route("#/sign-in"), "sign-in");
  assert.equal(route("#/sign-up"), "sign-up");
  assert.equal(route("#sign-up"), "sign-up");
  assert.equal(route("#/sign-up?from=menu"), "sign-up");
  assert.equal(route("#/chat"), "chat");
});

test("no address, or one naming no view, is the chat", () => {
  assert.equal(route(""), "chat");
  assert.equal(route("#/"), "chat");
  assert.equal(route("#/somewhere"), "chat");
});

test("a conversation is opened by its number after #/chat/", () => {
  assert.equal(route("#/chat/12"), "chat");
  assert.equal(conversationOf("#/chat/12"), 12);
  assert.equal(conversationOf("#chat/3"), 3);
  for (const hash of ["", "#/chat", "#/chat/", "#/chat/x", "#/chat/1/2", "#/sign-in"]) {
    assert.equal(conversationOf(hash), null, hash);
  }
});

test("Transcribe, profile and administration are screens within the chat's view", () => {
  for (const hash of ["#/transcribe", "#/profile", "#/admin", "#/admin/connections"]) assert.equal(route(hash), "chat", hash);
  assert.deepEqual(panelOf("#/transcribe"), { name: "transcribe" });
  assert.deepEqual(panelOf("#profile"), { name: "profile", tab: "account" });
  assert.deepEqual(panelOf("#/profile/account"), { name: "profile", tab: "account" });
  assert.deepEqual(panelOf("#/profile/connections"), { name: "profile", tab: "connections" });
  assert.deepEqual(panelOf("#/profile/files"), { name: "profile", tab: "files" });
  assert.deepEqual(panelOf("#/profile/appearance"), { name: "profile", tab: "appearance" });
  assert.equal(panelOf("#/admin/appearance"), null);
  assert.deepEqual(panelOf("#/admin"), { name: "admin", tab: "connections" });
  assert.deepEqual(panelOf("#/admin/users"), { name: "admin", tab: "users" });
  assert.deepEqual(panelOf("#/admin/connections"), { name: "admin", tab: "connections" });
  for (const hash of ["", "#/chat", "#/chat/1", "#/transcribe/1", "#/transcribe/servers", "#/transcriber",
    "#/profile/users", "#/admin/files", "#/profile/servers", "#/admin/servers", "#/admin/other"]) {
    assert.equal(panelOf(hash), null, hash);
  }
});

test("coming back from Nextcloud is a view of its own, with the failure after failed=", () => {
  assert.equal(route("#/nextcloud"), "nextcloud");
  assert.equal(route("#/nextcloud?failed=nextcloud_state"), "nextcloud");
  assert.equal(failedOf("#/nextcloud?failed=nextcloud_state"), "nextcloud_state");
  assert.equal(failedOf("#nextcloud?x=1&failed=nextcloud_denied"), "nextcloud_denied");
  assert.equal(failedOf("#/nextcloud?failed=nextcloud_failed&x=1"), "nextcloud_failed");
  for (const hash of ["", "#/nextcloud", "#/nextcloud?failed=", "#/nextcloud?unfailed=x", "#/sign-in?failed=nextcloud_state",
    "#/nextcloud?failed=Nextcloud", "#/nextcloud?failed=a.b"]) {
    assert.equal(failedOf(hash), null, hash);
  }
});
