# Changelog

## [0.22.0](https://github.com/arisu-archive/plana-flatbuffers/compare/v0.21.0...v0.22.0) (2026-12-29)


### Features

* **apk:** generate schema for 1.76.490871 ([#91](https://github.com/arisu-archive/plana-flatbuffers/issues/91)) ([9c6310f](https://github.com/arisu-archive/plana-flatbuffers/commit/9c6310f6037b084d333f61bdfbb52d2e153adf2b))

## [0.21.0](https://github.com/arisu-archive/plana-flatbuffers/compare/v0.20.0...v0.21.0) (2026-12-23)


### Features

* **apk:** generate schema for 1.76.488433 ([#89](https://github.com/arisu-archive/plana-flatbuffers/issues/89)) ([9e076f7](https://github.com/arisu-archive/plana-flatbuffers/commit/9e076f75e1f1fe7c5dbb09c7c59d9d98688eba08))

## [0.20.0](https://github.com/arisu-archive/plana-flatbuffers/compare/v0.19.0...v0.20.0) (2026-12-16)


### ⚠ BREAKING CHANGES

* **schema:** FlatData.StatType (and MX.Data.Excel.StatType) previously captured the 10-entry MX.MinigameShooting.StatType enum instead of the 102-entry FlatData.StatType enum, causing incorrect numeric IDs (for example AttackPower 0 -> 2, DefensePower 1 -> 3, MoveSpeed 2 -> 13, CriticalDamageRate 5 -> 12) and six minigame-only names (AttackRange, CriticalRate, EvasionRate, Hp, LifeStealRate, ShotTime) that are removed with no aliases. In addition, MX.Data.Excel.ConquestConditionType (9 wrong entries -> 5 canonical FlatData entries) and MX.Data.Excel.MultipleConditionCheckType (2 entries -> 3 entries adding Count = 2) now alias their canonical FlatData definitions, and FlatData.CharacterDialogEmojiExcel (18 -> 7 fields) and FlatData.GachaSelectPickupGroupExcel (3 -> 4 fields) now match their original FlatData C# layouts while MX.Data.Excel keeps its independent 18- and 3-field layouts. Planned for v0.20.0 subject to Release Please tags.

### Bug Fixes

* **schema:** regenerate 1.75.479435 with canonical FlatData enums and tables ([344ff61](https://github.com/arisu-archive/plana-flatbuffers/commit/344ff61b6fc735ca5ab79c3aa7fa85956cf0f5cb))

## [0.19.0](https://github.com/arisu-archive/plana-flatbuffers/compare/v0.18.0...v0.19.0) (2026-12-08)


### Features

* **apk:** generate schema for 1.75.479435 ([#85](https://github.com/arisu-archive/plana-flatbuffers/issues/85)) ([b81eae0](https://github.com/arisu-archive/plana-flatbuffers/commit/b81eae0c6f468f565e3061d68f7e3f987367a738))


### Bug Fixes

* **workflow:** correct URL for downloading decompiled zip file ([86877ee](https://github.com/arisu-archive/plana-flatbuffers/commit/86877ee5c630f9249ef25f320169f99d29148458))

## [0.18.0](https://github.com/arisu-archive/plana-flatbuffers/compare/v0.17.0...v0.18.0) (2026-10-28)


### Features

* **apk:** generate schema for 1.74.471552 ([#82](https://github.com/arisu-archive/plana-flatbuffers/issues/82)) ([53f20fb](https://github.com/arisu-archive/plana-flatbuffers/commit/53f20fb86baa5be91c720f1d5fef600ca75a94e9))

## [0.17.0](https://github.com/arisu-archive/plana-flatbuffers/compare/v0.16.0...v0.17.0) (2026-09-25)


### Features

* **apk:** generate schema for 1.73.459696 ([#80](https://github.com/arisu-archive/plana-flatbuffers/issues/80)) ([d58fb2b](https://github.com/arisu-archive/plana-flatbuffers/commit/d58fb2b9c96403b2e8e7cd5018133c42b379e876))

## [0.16.0](https://github.com/arisu-archive/plana-flatbuffers/compare/v0.15.0...v0.16.0) (2026-08-26)


### Features

* **apk:** generate schema for 1.72.452186 ([#78](https://github.com/arisu-archive/plana-flatbuffers/issues/78)) ([91c360c](https://github.com/arisu-archive/plana-flatbuffers/commit/91c360c384a3e03a79a16e90b41bedfaf9bc5913))

## [0.15.0](https://github.com/arisu-archive/plana-flatbuffers/compare/v0.14.0...v0.15.0) (2026-08-24)


### Features

* **apk:** generate schema for 1.71.449178 ([#75](https://github.com/arisu-archive/plana-flatbuffers/issues/75)) ([e3658f0](https://github.com/arisu-archive/plana-flatbuffers/commit/e3658f0d30c0856c73d7f15bb80f5b4676e10b5c))

## [0.14.0](https://github.com/arisu-archive/plana-flatbuffers/compare/v0.13.0...v0.14.0) (2026-08-24)


### Features

* **apk:** generate schema for 1.71.449178 ([#72](https://github.com/arisu-archive/plana-flatbuffers/issues/72)) ([1e3712d](https://github.com/arisu-archive/plana-flatbuffers/commit/1e3712d464bc563d6146889121a5bbd06aa7b537))
* **python:** package JP FlatBuffers bindings ([#71](https://github.com/arisu-archive/plana-flatbuffers/issues/71)) ([4bcb7d0](https://github.com/arisu-archive/plana-flatbuffers/commit/4bcb7d016777d2a6cc37cea2b2e41a39ecec5359))
* **release:** set up release workflow and configuration files ([#68](https://github.com/arisu-archive/plana-flatbuffers/issues/68)) ([aed43a3](https://github.com/arisu-archive/plana-flatbuffers/commit/aed43a32f4c690110729b82389cab24abedfe7d5))
