"""Regression tests for shared FlatData/Excel enum layout and tooling."""

from __future__ import annotations

import importlib
import keyword
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[2]
SCRIPT_PATH = ROOT / ".scripts" / "shared_enums.py"
PYTHON_ROOT = ROOT / "python"

MINIGAME_ONLY_STAT_NAMES = (
    "AttackRange",
    "CriticalRate",
    "EvasionRate",
    "Hp",
    "LifeStealRate",
    "ShotTime",
)


def run_shared_enums(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-B", str(SCRIPT_PATH), *args],
        capture_output=True,
        text=True,
        check=False,
    )


def snapshot_tree(directory: Path) -> dict[Path, bytes]:
    return {
        path.relative_to(directory): path.read_bytes()
        for path in sorted(directory.rglob("*"))
        if path.is_file()
    }


def write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


class RepositoryBindingsRegressionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        if str(PYTHON_ROOT) not in sys.path:
            sys.path.insert(0, str(PYTHON_ROOT))

    def _import_fresh(self, module_name: str):
        sys.modules.pop(module_name, None)
        return importlib.import_module(module_name)

    def test_stat_type_uses_canonical_flatdata_definition_and_excel_reexport(self) -> None:
        self.assertTrue((ROOT / ".schema" / "flatdata" / "StatType.fbs").is_file())
        self.assertFalse((ROOT / ".schema" / "excel" / "StatType.fbs").exists())

        flat_mod = self._import_fresh("FlatData.StatType")
        excel_mod = self._import_fresh("MX.Data.Excel.StatType")

        self.assertIs(excel_mod.StatType, flat_mod.StatType)
        self.assertEqual(flat_mod.StatType.__module__, "FlatData.StatType")

        values = {
            k: v
            for k, v in vars(flat_mod.StatType).items()
            if not k.startswith("__") and type(v) is int
        }
        self.assertEqual(len(values), 102)
        self.assertEqual(values["None_"], 0)
        self.assertEqual(values["MaxHP"], 1)
        self.assertEqual(values["AttackPower"], 2)
        self.assertEqual(values["DefensePower"], 3)
        self.assertEqual(values["HealPower"], 4)
        self.assertEqual(values["MoveSpeed"], 13)
        self.assertEqual(values["Max"], 101)
        for wrong_name in MINIGAME_ONLY_STAT_NAMES:
            self.assertNotIn(wrong_name, values)

    def test_sibling_condition_enums_share_canonical_flatdata_class(self) -> None:
        expectations = {
            "ConquestConditionType": {
                "None_": 0,
                "OpenDateOffset": 1,
                "ItemAcquire": 2,
                "ParcelUse": 3,
                "KillUnit": 4,
            },
            "MultipleConditionCheckType": {
                "And": 0,
                "Or": 1,
                "Count": 2,
            },
        }
        for name, expected in expectations.items():
            self.assertFalse((ROOT / ".schema" / "excel" / f"{name}.fbs").exists())
            flat_mod = self._import_fresh(f"FlatData.{name}")
            excel_mod = self._import_fresh(f"MX.Data.Excel.{name}")
            self.assertIs(getattr(excel_mod, name), getattr(flat_mod, name))
            actual = {
                k: v
                for k, v in vars(getattr(flat_mod, name)).items()
                if not k.startswith("__") and type(v) is int
            }
            self.assertEqual(actual, expected)

    def test_python_keyword_escapes_preserved_through_excel_reexport(self) -> None:
        flat_tag = self._import_fresh("FlatData.Tag")
        excel_tag = self._import_fresh("MX.Data.Excel.Tag")
        self.assertIs(excel_tag.Tag, flat_tag.Tag)
        for kw in ("as", "if", "in", "is", "or"):
            self.assertTrue(keyword.iskeyword(kw))
            self.assertTrue(hasattr(excel_tag.Tag, kw + "_"))
            self.assertEqual(
                getattr(excel_tag.Tag, kw + "_"), getattr(flat_tag.Tag, kw + "_")
            )

    def test_jp_same_named_tables_keep_independent_layouts_and_round_trip(self) -> None:
        flat_emoji_mod = self._import_fresh("FlatData.CharacterDialogEmojiExcel")
        flat_emoji_tbl_mod = self._import_fresh(
            "FlatData.CharacterDialogEmojiExcelTable"
        )
        excel_emoji_mod = self._import_fresh(
            "MX.Data.Excel.CharacterDialogEmojiExcel"
        )

        flat_emoji = flat_emoji_mod.CharacterDialogEmojiExcelT(
            groupId=101,
            targetIndex=2,
            dialogType="Emoji",
            duration=3000,
            hideUi=True,
            localizeKr="안녕",
            localizeJp="こんにちは",
        )
        self.assertFalse(hasattr(flat_emoji, "durationAdd"))
        self.assertFalse(hasattr(flat_emoji, "voiceId"))

        flat_emoji_tbl = flat_emoji_tbl_mod.CharacterDialogEmojiExcelTableT(
            dataList=[flat_emoji]
        )
        restored_flat_tbl = (
            flat_emoji_tbl_mod.CharacterDialogEmojiExcelTableT.from_bytes(
                flat_emoji_tbl.to_bytes()
            )
        )
        self.assertEqual(len(restored_flat_tbl.dataList), 1)
        row = restored_flat_tbl.dataList[0]
        self.assertEqual(row.groupId, 101)
        self.assertEqual(row.targetIndex, 2)
        self.assertEqual(row.dialogType, "Emoji")
        self.assertEqual(row.duration, 3000)
        self.assertTrue(row.hideUi)
        self.assertEqual(row.localizeKr, "안녕")
        self.assertEqual(row.localizeJp, "こんにちは")

        excel_emoji = excel_emoji_mod.CharacterDialogEmojiExcelT(
            groupId=202,
            targetIndex=5,
            dialogType="Voice",
            duration=1500,
            durationAdd=250,
            hideUi=False,
            localizeKr="kr",
            localizeJp="jp",
            voiceId=[11, 22],
            characterId=10001,
            costumeUniqueId=20002,
            displayOrder=3,
            collectionVisible=True,
            cvCollectionType=1,
            cvUnlockScenarioType=2,
            scenarioGroupId=30003,
            unlockEventSeason=40004,
            localizeCvGroup="cv_group",
        )
        import flatbuffers

        builder = flatbuffers.Builder(0)
        builder.Finish(excel_emoji.Pack(builder))
        restored_excel_emoji = (
            excel_emoji_mod.CharacterDialogEmojiExcelT.InitFromPackedBuf(
                bytes(builder.Output())
            )
        )
        self.assertEqual(restored_excel_emoji.groupId, 202)
        self.assertEqual(restored_excel_emoji.durationAdd, 250)
        self.assertEqual(list(restored_excel_emoji.voiceId), [11, 22])
        self.assertEqual(restored_excel_emoji.localizeCvGroup, b"cv_group")

        flat_gacha_mod = self._import_fresh("FlatData.GachaSelectPickupGroupExcel")
        flat_gacha_tbl_mod = self._import_fresh(
            "FlatData.GachaSelectPickupGroupExcelTable"
        )
        excel_gacha_mod = self._import_fresh(
            "MX.Data.Excel.GachaSelectPickupGroupExcel"
        )

        flat_gacha = flat_gacha_mod.GachaSelectPickupGroupExcelT(
            id=1, nameKr="픽업", gachaGroupId=77, characterId=10099
        )
        flat_gacha_tbl = flat_gacha_tbl_mod.GachaSelectPickupGroupExcelTableT(
            dataList=[flat_gacha]
        )
        restored_gacha_tbl = (
            flat_gacha_tbl_mod.GachaSelectPickupGroupExcelTableT.from_bytes(
                flat_gacha_tbl.to_bytes()
            )
        )
        self.assertEqual(len(restored_gacha_tbl.dataList), 1)
        g_row = restored_gacha_tbl.dataList[0]
        self.assertEqual(g_row.id, 1)
        self.assertEqual(g_row.nameKr, "픽업")
        self.assertEqual(g_row.gachaGroupId, 77)
        self.assertEqual(g_row.characterId, 10099)

        excel_gacha = excel_gacha_mod.GachaSelectPickupGroupExcelT(
            id=9, gachaGroupId=88, characterId=20099
        )
        self.assertFalse(hasattr(excel_gacha, "nameKr"))
        builder2 = flatbuffers.Builder(0)
        builder2.Finish(excel_gacha.Pack(builder2))
        restored_excel_gacha = (
            excel_gacha_mod.GachaSelectPickupGroupExcelT.InitFromPackedBuf(
                bytes(builder2.Output())
            )
        )
        self.assertEqual(restored_excel_gacha.id, 9)
        self.assertEqual(restored_excel_gacha.gachaGroupId, 88)
        self.assertEqual(restored_excel_gacha.characterId, 20099)


class SharedEnumsToolTests(unittest.TestCase):
    def _build_fixture(self, root: Path) -> tuple[Path, Path]:
        flat = root / ".schema" / "flatdata"
        excel = root / ".schema" / "excel"
        write_text(
            flat / "Alpha.fbs",
            "namespace FlatData;\n\nenum Alpha: int {\n    None = 0,\n    First = 1,\n}",
        )
        write_text(
            flat / "Beta.fbs",
            "namespace FlatData;\n\nenum Beta: int {\n    Zero = 0,\n    go = 7,\n}",
        )
        # Genuine local namesake with identical content in both namespaces (NO marker)
        write_text(
            flat / "LocalSame.fbs",
            "namespace FlatData;\n\nenum LocalSame: int {\n    A = 0,\n    B = 1,\n}",
        )
        write_text(
            excel / "Alpha.fbs",
            "// arona-unflatd: source-enum FlatData.Alpha\n"
            "namespace MX.Data.Excel;\n\n"
            "enum Alpha: int {\n    None = 0,\n    First = 1,\n}",
        )
        write_text(
            excel / "Beta.fbs",
            "// arona-unflatd: source-enum FlatData.Beta\n"
            "namespace MX.Data.Excel;\n\n"
            "enum Beta: int {\n    Zero = 0,\n    go = 7,\n}",
        )
        write_text(
            excel / "LocalSame.fbs",
            "namespace MX.Data.Excel;\n\nenum LocalSame: int {\n    A = 0,\n    B = 1,\n}",
        )
        write_text(
            excel / "MultiConsumerExcel.fbs",
            'include "Alpha.fbs";\n'
            'include "Beta.fbs";\n'
            'include "LocalSame.fbs";\n\n'
            "namespace MX.Data.Excel;\n\n"
            "table MultiConsumerExcel {\n"
            "    alpha_scalar: Alpha;\n"
            "    alpha_vec: [Alpha];\n"
            "    beta_vec: [Beta];\n"
            "    local_scalar: LocalSame;\n"
            "    local_vec: [LocalSame];\n"
            "}\n\n"
            "root_type MultiConsumerExcel;",
        )
        return flat, excel

    def test_normalize_multiple_imports_scalar_vector_local_namesake_and_rerun(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            flat, excel = self._build_fixture(Path(tmp))
            res = run_shared_enums(
                "normalize",
                "--flatdata-schema",
                str(flat),
                "--excel-schema",
                str(excel),
            )
            self.assertEqual(res.returncode, 0, res.stderr)

            # Shared enums removed from excel; local namesake kept untouched
            self.assertFalse((excel / "Alpha.fbs").exists())
            self.assertFalse((excel / "Beta.fbs").exists())
            self.assertTrue((excel / "LocalSame.fbs").is_file())
            self.assertTrue((flat / "Alpha.fbs").is_file())
            self.assertTrue((flat / "Beta.fbs").is_file())

            consumer = (excel / "MultiConsumerExcel.fbs").read_text(encoding="utf-8")
            self.assertIn('include "../flatdata/Alpha.fbs";', consumer)
            self.assertIn('include "../flatdata/Beta.fbs";', consumer)
            self.assertIn('include "LocalSame.fbs";', consumer)
            self.assertIn("alpha_scalar: FlatData.Alpha;", consumer)
            self.assertIn("alpha_vec: [FlatData.Alpha];", consumer)
            self.assertIn("beta_vec: [FlatData.Beta];", consumer)
            self.assertIn("local_scalar: LocalSame;", consumer)
            self.assertIn("local_vec: [LocalSame];", consumer)

            # Rerun on already-normalized tree is idempotent
            after_first = snapshot_tree(Path(tmp) / ".schema")
            res2 = run_shared_enums(
                "normalize",
                "--flatdata-schema",
                str(flat),
                "--excel-schema",
                str(excel),
            )
            self.assertEqual(res2.returncode, 0, res2.stderr)
            self.assertEqual(snapshot_tree(Path(tmp) / ".schema"), after_first)

    def test_stage_flat_view_and_emit_aliases(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            flat, excel = self._build_fixture(root)
            res = run_shared_enums(
                "normalize",
                "--flatdata-schema",
                str(flat),
                "--excel-schema",
                str(excel),
            )
            self.assertEqual(res.returncode, 0, res.stderr)

            staged = root / "staged"
            res_stage = run_shared_enums(
                "stage-flat-view",
                "--flatdata-schema",
                str(flat),
                "--excel-schema",
                str(excel),
                "--output",
                str(staged),
            )
            self.assertEqual(res_stage.returncode, 0, res_stage.stderr)
            self.assertTrue((staged / "Alpha.fbs").is_file())
            self.assertTrue((staged / "Beta.fbs").is_file())
            self.assertTrue((staged / "LocalSame.fbs").is_file())
            staged_consumer = (staged / "MultiConsumerExcel.fbs").read_text(
                encoding="utf-8"
            )
            self.assertIn('include "Alpha.fbs";', staged_consumer)
            self.assertIn("alpha_scalar: Alpha;", staged_consumer)
            self.assertIn("alpha_vec: [Alpha];", staged_consumer)
            self.assertIn("beta_vec: [Beta];", staged_consumer)
            self.assertIn("namespace MX.Data.Excel;", (staged / "Alpha.fbs").read_text(encoding="utf-8"))

            # Seed canonical Go and Python enum files (simulating flatc output, incl. keyword escapes)
            go_flat = root / "go" / "flatdata"
            go_excel = root / "go" / "excel"
            py_flat = root / "python" / "FlatData"
            py_excel = root / "python" / "MX" / "Data" / "Excel"
            write_text(
                go_flat / "Alpha.go",
                "package flatdata\n\n"
                "type Alpha int32\n\n"
                "const (\n"
                "\tAlphaNone Alpha = 0\n"
                "\tAlphaFirst Alpha = 1\n"
                ")\n\n"
                'var EnumNamesAlpha = map[Alpha]string{AlphaNone: "None", AlphaFirst: "First"}\n'
                'var EnumValuesAlpha = map[string]Alpha{"None": AlphaNone, "First": AlphaFirst}\n',
            )
            write_text(
                go_flat / "Beta.go",
                "package flatdata\n\n"
                "type Beta int32\n\n"
                "const (\n"
                "\tBetaZero Beta = 0\n"
                "\tBetago_ Beta = 7\n"
                ")\n\n"
                'var EnumNamesBeta = map[Beta]string{BetaZero: "Zero", Betago_: "go"}\n'
                'var EnumValuesBeta = map[string]Beta{"Zero": BetaZero, "go": Betago_}\n',
            )
            write_text(py_flat / "Alpha.py", "class Alpha(object):\n    None_ = 0\n    First = 1\n")
            write_text(py_flat / "Beta.py", "class Beta(object):\n    Zero = 0\n    go = 7\n")

            res_alias = run_shared_enums(
                "emit-aliases",
                "--flatdata-schema",
                str(flat),
                "--excel-schema",
                str(excel),
                "--go-flatdata-dir",
                str(go_flat),
                "--go-excel-dir",
                str(go_excel),
                "--go-module",
                "example.com/test/go",
                "--python-flatdata-dir",
                str(py_flat),
                "--python-excel-dir",
                str(py_excel),
            )
            self.assertEqual(res_alias.returncode, 0, res_alias.stderr)

            go_alpha = (go_excel / "Alpha.go").read_text(encoding="utf-8")
            self.assertIn("type Alpha = flatdata.Alpha", go_alpha)
            self.assertIn("AlphaNone  Alpha = flatdata.AlphaNone", go_alpha)
            self.assertIn("AlphaFirst Alpha = flatdata.AlphaFirst", go_alpha)
            self.assertIn("var EnumNamesAlpha = flatdata.EnumNamesAlpha", go_alpha)
            self.assertIn("var EnumValuesAlpha = flatdata.EnumValuesAlpha", go_alpha)
            self.assertNotIn("= 0", go_alpha)
            self.assertNotIn("= 1", go_alpha)

            go_beta = (go_excel / "Beta.go").read_text(encoding="utf-8")
            self.assertIn("Betago_  Beta = flatdata.Betago_", go_beta)
            self.assertNotIn("= 7", go_beta)

            py_alpha = (py_excel / "Alpha.py").read_text(encoding="utf-8")
            self.assertIn("from FlatData.Alpha import Alpha", py_alpha)
            self.assertNotIn("None_ = 0", py_alpha)
            self.assertFalse((go_excel / "LocalSame.go").exists())
            self.assertFalse((py_excel / "LocalSame.py").exists())

    def test_missing_canonical_enum_fails_without_modifying_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            flat, excel = self._build_fixture(root)
            (flat / "Alpha.fbs").unlink()
            before = snapshot_tree(root / ".schema")

            res = run_shared_enums(
                "normalize",
                "--flatdata-schema",
                str(flat),
                "--excel-schema",
                str(excel),
            )
            self.assertNotEqual(res.returncode, 0)
            self.assertIn("missing canonical", res.stderr.lower())
            self.assertEqual(snapshot_tree(root / ".schema"), before)

    def test_conflicting_canonical_values_fail_without_modifying_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            flat, excel = self._build_fixture(root)
            write_text(
                flat / "Alpha.fbs",
                "namespace FlatData;\n\nenum Alpha: int {\n    None = 0,\n    First = 99,\n}",
            )
            before = snapshot_tree(root / ".schema")

            res = run_shared_enums(
                "normalize",
                "--flatdata-schema",
                str(flat),
                "--excel-schema",
                str(excel),
            )
            self.assertNotEqual(res.returncode, 0)
            self.assertIn("conflicting canonical enum values", res.stderr.lower())
            self.assertEqual(snapshot_tree(root / ".schema"), before)

    def test_conflicting_canonical_base_type_fails_without_modifying_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            flat, excel = self._build_fixture(root)
            write_text(
                flat / "Alpha.fbs",
                "namespace FlatData;\n\nenum Alpha: short {\n    None = 0,\n    First = 1,\n}",
            )
            before = snapshot_tree(root / ".schema")

            res = run_shared_enums(
                "normalize",
                "--flatdata-schema",
                str(flat),
                "--excel-schema",
                str(excel),
            )
            self.assertNotEqual(res.returncode, 0)
            self.assertIn("conflicting canonical enum base type", res.stderr.lower())
            self.assertEqual(snapshot_tree(root / ".schema"), before)

    def test_malformed_marker_inputs_fail_without_modifying_files(self) -> None:
        cases = [
            (
                "wrong_source_namespace",
                "// arona-unflatd: source-enum Other.Alpha\n"
                "namespace MX.Data.Excel;\n\nenum Alpha: int {\n    None = 0,\n    First = 1,\n}",
            ),
            (
                "mismatched_enum_name",
                "// arona-unflatd: source-enum FlatData.Other\n"
                "namespace MX.Data.Excel;\n\nenum Alpha: int {\n    None = 0,\n    First = 1,\n}",
            ),
            (
                "marker_not_first_line",
                "namespace MX.Data.Excel;\n"
                "// arona-unflatd: source-enum FlatData.Alpha\n"
                "enum Alpha: int {\n    None = 0,\n    First = 1,\n}",
            ),
            (
                "marked_table_rejected",
                "// arona-unflatd: source-enum FlatData.Alpha\n"
                "namespace MX.Data.Excel;\n\ntable Alpha {\n    id: int;\n}",
            ),
        ]
        for label, bad_content in cases:
            with self.subTest(case=label):
                with tempfile.TemporaryDirectory() as tmp:
                    root = Path(tmp)
                    flat, excel = self._build_fixture(root)
                    write_text(excel / "Alpha.fbs", bad_content)
                    before = snapshot_tree(root / ".schema")

                    res = run_shared_enums(
                        "normalize",
                        "--flatdata-schema",
                        str(flat),
                        "--excel-schema",
                        str(excel),
                    )
                    self.assertNotEqual(res.returncode, 0, label)
                    self.assertIn("error:", res.stderr.lower(), label)
                    self.assertEqual(snapshot_tree(root / ".schema"), before, label)

    def test_collision_between_local_namesake_and_shared_import_fails(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            flat, excel = self._build_fixture(root)
            write_text(
                excel / "CollideExcel.fbs",
                'include "../flatdata/LocalSame.fbs";\n\n'
                "namespace MX.Data.Excel;\n\n"
                "table CollideExcel {\n"
                "    val: FlatData.LocalSame;\n"
                "}\n\nroot_type CollideExcel;",
            )
            before = snapshot_tree(root / ".schema")

            res = run_shared_enums(
                "normalize",
                "--flatdata-schema",
                str(flat),
                "--excel-schema",
                str(excel),
            )
            self.assertNotEqual(res.returncode, 0)
            self.assertIn("collision", res.stderr.lower())
            self.assertEqual(snapshot_tree(root / ".schema"), before)

    def test_unqualified_field_with_cross_namespace_include_fails(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            flat = root / ".schema" / "flatdata"
            excel = root / ".schema" / "excel"
            write_text(
                flat / "Alpha.fbs",
                "namespace FlatData;\n\nenum Alpha: int {\n    None = 0,\n}",
            )
            write_text(
                excel / "BrokenExcel.fbs",
                'include "../flatdata/Alpha.fbs";\n\n'
                "namespace MX.Data.Excel;\n\n"
                "table BrokenExcel {\n"
                "    val: Alpha;\n"
                "}\n\nroot_type BrokenExcel;",
            )
            res = run_shared_enums(
                "normalize",
                "--flatdata-schema",
                str(flat),
                "--excel-schema",
                str(excel),
            )
            self.assertNotEqual(res.returncode, 0)
            self.assertIn("unqualified reference", res.stderr.lower())

    def test_path_traversal_include_fails(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            flat = root / ".schema" / "flatdata"
            excel = root / ".schema" / "excel"
            write_text(
                flat / "Alpha.fbs",
                "namespace FlatData;\n\nenum Alpha: int {\n    None = 0,\n}",
            )
            write_text(
                excel / "BadIncludeExcel.fbs",
                'include "../../etc/Alpha.fbs";\n\n'
                "namespace MX.Data.Excel;\n\n"
                "table BadIncludeExcel {\n"
                "    val: FlatData.Alpha;\n"
                "}\n\nroot_type BadIncludeExcel;",
            )
            res = run_shared_enums(
                "normalize",
                "--flatdata-schema",
                str(flat),
                "--excel-schema",
                str(excel),
            )
            self.assertNotEqual(res.returncode, 0)
            self.assertIn("invalid include path", res.stderr.lower())


if __name__ == "__main__":
    unittest.main()
