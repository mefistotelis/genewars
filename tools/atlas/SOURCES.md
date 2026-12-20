# Sources and limits

This reader targets two known Watcom LE images. It uses only the local inputs below and contains no executable payloads or generated disassembly.

| Input | SHA-256 or format |
|---|---|
| July 1996 Beta2 | `824bcf84a6bff6f3b98ec8eb94e376b37ee55eb0a2fa1dbbb3d4a3b6f3249d1e` |
| November 1996 patched v1.1 | `2a0a51a5a8170cb7555cc0a745c08ed371c1500503d5cec08d77190d39822a3f` |
| Optional MAP | ASCII [RE helpers](https://github.com/mefistotelis/genewars-re-helpers) v1.1 layout with an Address / Publics by Value table. Limit 8 MiB per input. Expected results in REPRODUCE use helpers `a85d5c51` blob `ea52cdc7…`, SHA-256 `cef26954…` (LF). |

Mefistotelis described the [v1.1 recovery goal](https://github.com/mefistotelis/genewars-re-helpers/issues/3). The coordinate check reflects the [consumer's use of the parsed number](https://github.com/mefistotelis/le_disasm/blob/7223572a56a8c7223e82ba0585380188ed784381/src/symbol_ld_map.cpp#L212-L229). Atlas does not run or emulate the disassembler. An issue in the audit is a prompt to investigate.

The standalone reader follows the LE image, address and Beta2 debug record work in the [GeneWars research project](https://github.com/catbalony/Genewars). Its tests use original synthetic structures. The public interfaces below are enough to check the arithmetic without the research repository.

- Read the LE object table and identity-mapped pages. The last physical page can be short. Virtual storage beyond the backed part has no file offset. This is a narrow reader for the pinned files.
- Read the Watcom debug footer at the end of Beta2. Require the block to start exactly where the physical LE image ends. Walk each section's public stream to its address table and keep the byte position of each record.
- Use one-based LE object numbers. A MAP coordinate for this reader already includes the object base. Never silently convert a different linker's MAP. Preserve rows that fail the convention.
- Read internal 16-bit and 32-bit fixups, including repeated records. Record positions refer to the original file. The reader provides no runtime state, function extent, instruction decoding, translation of names across builds or verified retail identity.

The research workspace contains other builds and much more data. This snapshot reconstructs the parts above from the specified files. It makes no completeness claim for the remaining research.
