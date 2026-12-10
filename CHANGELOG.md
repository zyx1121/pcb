# Changelog

## [0.4.3](https://github.com/zyx1121/pcb/compare/v0.4.3...v0.4.3) (2026-12-10)


### Features

* [fab] rotate matches an LCSC number as well as a footprint name ([#5](https://github.com/zyx1121/pcb/issues/5)) ([0402526](https://github.com/zyx1121/pcb/commit/04025263b7c5085f666a3992d0b8e7e959e57ace))
* CPL rotation from the EasyEDA footprint, side check in the jlc gate ([#8](https://github.com/zyx1121/pcb/issues/8)) ([fdd93a1](https://github.com/zyx1121/pcb/commit/fdd93a10f4e5c19d04591e3753b98b2e57e01bb2))
* kicad-druid and kicad-happy advice, pinned Freerouting 2.6.0 ([#3](https://github.com/zyx1121/pcb/issues/3)) ([be18422](https://github.com/zyx1121/pcb/commit/be184224dbe940ca4b8a4d46b6577086ea749e2a))
* pcb plugin with skill, pcbkit gates and JLCPCB MCP ([#1](https://github.com/zyx1121/pcb/issues/1)) ([67393b9](https://github.com/zyx1121/pcb/commit/67393b9f6d8efbf41a4d17e0ad0aaf6f146c4de9))


### Bug fixes

* **fab:** mirror bottom-side CPL angles to the top view (0.4.3) ([#12](https://github.com/zyx1121/pcb/issues/12)) ([92b054a](https://github.com/zyx1121/pcb/commit/92b054a59e49e3140afee7b1005404eb57ce0743))
* one BOM line per LCSC number, no not-fitted parts in the CPL ([#6](https://github.com/zyx1121/pcb/issues/6)) ([69d6c66](https://github.com/zyx1121/pcb/commit/69d6c66d0c4e5bb5c2e2304b98196d2b583759dc))
* reproduce every rules lint, list parts without a rotation entry, document remote runs ([#2](https://github.com/zyx1121/pcb/issues/2)) ([d5c4ae2](https://github.com/zyx1121/pcb/commit/d5c4ae2866a92cec94859372ea33aa8cfbe86875))
* single-row parts take no angle from EasyEDA; fab lists parts to check in the preview (0.4.1) ([#10](https://github.com/zyx1121/pcb/issues/10)) ([b322ca6](https://github.com/zyx1121/pcb/commit/b322ca6e1ed8aa0cd299663881f0ad111e9f36a2))


### Continuous integration

* align with the house repo standard ([#13](https://github.com/zyx1121/pcb/issues/13)) ([c8f5aec](https://github.com/zyx1121/pcb/commit/c8f5aecb34d8663665945a03c9aba2282b3261c6))
