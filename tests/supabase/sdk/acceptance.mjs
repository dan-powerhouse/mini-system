import assert from "node:assert/strict";
import { createPublicKey, verify } from "node:crypto";
import { readFileSync } from "node:fs";
import { Client, StreamableHTTPClientTransport, UnauthorizedError } from "@modelcontextprotocol/client";

const { accessToken, idToken, entityId } = JSON.parse(readFileSync(0, "utf8"));
const issuer = "http://127.0.0.1:54321/auth/v1";
// The SDK connects to the loopback adapter launched by local_adapter.py.
const adapter = new URL("http://127.0.0.1:8000");

function connection(token) {
  return {
    client: new Client(
      { name: "mini-system-acceptance", version: "1.0.0" },
      { versionNegotiation: { mode: { pin: "2026-07-28" } } },
    ),
    transport: new StreamableHTTPClientTransport(adapter, { authProvider: { token: async () => token } }),
  };
}

const jwks = await fetch(`${issuer}/.well-known/jwks.json`);
assert.ok(jwks.ok, "Auth JWKS is unavailable");
const { keys } = await jwks.json();
const [header, payload, signature] = idToken.split(".");
const { kid } = JSON.parse(Buffer.from(header, "base64url"));
const { iss, exp } = JSON.parse(Buffer.from(payload, "base64url"));
const jwk = keys.find(key => key.kid === kid);
assert.ok(jwk && iss === issuer && exp > Date.now() / 1000, "ID token issuer, key or expiry is invalid");
const key = createPublicKey({ key: jwk, format: "jwk" });
assert.ok(verify("sha256", Buffer.from(`${header}.${payload}`), { key, dsaEncoding: "ieee-p1363" },
  Buffer.from(signature, "base64url")), "ID token signature is invalid");

const rejected = connection(idToken);
try {
  await assert.rejects(() => rejected.client.connect(rejected.transport), UnauthorizedError);
  console.log("PASS: official MCP client received 401 with a valid ES256 ID token");
} finally {
  await rejected.client.close();
}

const { client, transport } = connection(accessToken);
try {
  await client.connect(transport);
  assert.ok(client.getDiscoverResult(), "MCP discovery is missing");
  const { tools } = await client.listTools();
  assert.ok(tools.some(tool => tool.name === "get_entity"), "Entity tool is missing");
  const result = await client.callTool({ name: "get_entity", arguments: { id: entityId } });
  assert.equal(result.isError ?? false, false);
  assert.equal(result.structuredContent?.entity?.id, entityId);
  const uri = "entitygraph://predicates";
  const { resources } = await client.listResources();
  assert.ok(resources.some(resource => resource.uri === uri), "Predicates resource is missing");
  const { contents } = await client.readResource({ uri });
  assert.equal(contents[0]?.uri, uri);
  console.log("PASS: official MCP client completed discovery, tool and resource operations");
} finally {
  await client.close();
}
