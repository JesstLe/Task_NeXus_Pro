# License signing configuration

The CLI generator requires `TASK_NEXUS_LICENSE_SECRET`; the local HTML generator asks for the signing value and does not save it. The previously committed signing value is compromised.

These are legacy symmetric signing tools. Shipping the same secret inside a desktop verifier cannot keep it private. Before using this licensing scheme commercially, migrate to a verifier that contains only a public key and keep signing credentials outside the application. This cleanup does not migrate or deploy a licensing protocol.
