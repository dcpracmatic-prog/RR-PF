# Vendored validation schemas

The files in this directory are the official CycloneDX 1.6 JSON Schema and
the two schemas it references. Their source is the OWASP CycloneDX
specification repository:

- `bom-1.6.schema.json`: upstream blob `b6c096a999d6ee9e408a9c3ae6c6227d6981c9ba`
- `spdx.schema.json`: upstream blob `566c4a32518c60778e55a56ccf71bf781320b279`
- `jsf-0.82.schema.json`: upstream blob `f46bfb1e52731ad1280123ff3e2bd29bd18d4bc2`

Source directory:
https://github.com/CycloneDX/specification/tree/master/schema

Schema identifier:
`http://cyclonedx.org/schema/bom-1.6.schema.json`

The upstream schema comments state that the JSON schemas are published under
the Apache License 2.0. They are vendored so CI can perform complete,
offline validation without resolving remote references at test time.
