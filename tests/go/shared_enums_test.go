package flatbuffers_test

import (
	"reflect"
	"testing"

	"github.com/arisu-archive/plana-flatbuffers/go/excel"
	"github.com/arisu-archive/plana-flatbuffers/go/flatdata"
)

func TestSharedStatTypeIdentityAndValues(t *testing.T) {
	t.Parallel()

	// Compile-time type identity between flatdata.StatType and excel.StatType.
	var asFlat flatdata.StatType = excel.StatTypeAttackPower
	var asExcel excel.StatType = flatdata.StatTypeMoveSpeed

	if asFlat != flatdata.StatTypeAttackPower || int32(asFlat) != 2 {
		t.Fatalf("unexpected AttackPower value: %v (%d)", asFlat, int32(asFlat))
	}
	if asExcel != excel.StatTypeMoveSpeed || int32(asExcel) != 13 {
		t.Fatalf("unexpected MoveSpeed value: %v (%d)", asExcel, int32(asExcel))
	}
	if len(flatdata.EnumValuesStatType) != 102 {
		t.Fatalf("expected 102 StatType members, got %d", len(flatdata.EnumValuesStatType))
	}
	if len(excel.EnumValuesStatType) != 102 {
		t.Fatalf("expected 102 excel.StatType members, got %d", len(excel.EnumValuesStatType))
	}
	if !reflect.DeepEqual(excel.EnumNamesStatType, flatdata.EnumNamesStatType) {
		t.Fatalf("excel.EnumNamesStatType diverged from flatdata.EnumNamesStatType")
	}
	if !reflect.DeepEqual(excel.EnumValuesStatType, flatdata.EnumValuesStatType) {
		t.Fatalf("excel.EnumValuesStatType diverged from flatdata.EnumValuesStatType")
	}
	if excel.StatTypeAttackPower.String() != "AttackPower" {
		t.Fatalf("unexpected String() for excel.StatTypeAttackPower: %q", excel.StatTypeAttackPower.String())
	}

	minigameOnly := []string{
		"AttackRange",
		"CriticalRate",
		"EvasionRate",
		"Hp",
		"LifeStealRate",
		"ShotTime",
	}
	for _, wrong := range minigameOnly {
		if _, ok := flatdata.EnumValuesStatType[wrong]; ok {
			t.Fatalf("unexpected minigame-only StatType member in flatdata: %s", wrong)
		}
		if _, ok := excel.EnumValuesStatType[wrong]; ok {
			t.Fatalf("unexpected minigame-only StatType member in excel: %s", wrong)
		}
	}
}

func TestSharedSiblingConditionEnumsAndKeywordEscapes(t *testing.T) {
	t.Parallel()

	var _ flatdata.ConquestConditionType = excel.ConquestConditionTypeKillUnit
	var _ excel.ConquestConditionType = flatdata.ConquestConditionTypeOpenDateOffset
	if len(excel.EnumValuesConquestConditionType) != 5 {
		t.Fatalf("expected 5 ConquestConditionType members, got %d", len(excel.EnumValuesConquestConditionType))
	}
	if excel.ConquestConditionTypeKillUnit.String() != "KillUnit" {
		t.Fatalf("unexpected ConquestConditionType.String(): %q", excel.ConquestConditionTypeKillUnit.String())
	}

	var _ flatdata.MultipleConditionCheckType = excel.MultipleConditionCheckTypeCount
	var _ excel.MultipleConditionCheckType = flatdata.MultipleConditionCheckTypeOr
	if len(excel.EnumValuesMultipleConditionCheckType) != 3 {
		t.Fatalf("expected 3 MultipleConditionCheckType members, got %d", len(excel.EnumValuesMultipleConditionCheckType))
	}
	if excel.MultipleConditionCheckTypeCount != 2 || excel.MultipleConditionCheckTypeCount.String() != "Count" {
		t.Fatalf("unexpected MultipleConditionCheckTypeCount: %v", excel.MultipleConditionCheckTypeCount)
	}

	var _ flatdata.Tag = excel.Taggo_
	var _ excel.Tag = flatdata.Tagif_
	if excel.Taggo_ != flatdata.Taggo_ || excel.Taggo_.String() != "go" {
		t.Fatalf("unexpected Taggo_: %v %q", excel.Taggo_, excel.Taggo_.String())
	}
	if excel.Tagif_ != flatdata.Tagif_ || excel.Tagif_.String() != "if" {
		t.Fatalf("unexpected Tagif_: %v %q", excel.Tagif_, excel.Tagif_.String())
	}
}

func TestExcelScalarAndVectorSharedEnumRoundTripAndRegistries(t *testing.T) {
	t.Parallel()

	scalar := &excel.CharacterStatsTransExcelDto{
		TransSupportStats:       flatdata.StatTypeAttackPower,
		EchelonExtensionType:    excel.EchelonExtensionTypeBase,
		TransSupportStatsFactor: 5000,
		StatTransType:           excel.StatTransTypeSpecialTransStat,
	}
	rawScalar, err := scalar.Marshal()
	if err != nil {
		t.Fatalf("marshal scalar dto: %v", err)
	}
	var gotScalar excel.CharacterStatsTransExcelDto
	if err := gotScalar.Unmarshal(rawScalar); err != nil {
		t.Fatalf("unmarshal scalar dto: %v", err)
	}
	if gotScalar.TransSupportStats != flatdata.StatTypeAttackPower {
		t.Fatalf("scalar StatType mismatch: got %v want %v", gotScalar.TransSupportStats, flatdata.StatTypeAttackPower)
	}

	vec := &excel.MultiFloorRaidStatChangeExcelDto{
		StatChangeID:     42,
		StatType:         []flatdata.StatType{flatdata.StatTypeMaxHP, flatdata.StatTypeAttackPower, flatdata.StatTypeMoveSpeed},
		StatAdd:          []int64{100, 200, 300},
		StatMultiply:     []int64{10000, 12000, 15000},
		ApplyCharacterID: []int64{10001},
	}
	rawVec, err := vec.Marshal()
	if err != nil {
		t.Fatalf("marshal vector dto: %v", err)
	}
	var gotVec excel.MultiFloorRaidStatChangeExcelDto
	if err := gotVec.Unmarshal(rawVec); err != nil {
		t.Fatalf("unmarshal vector dto: %v", err)
	}
	if !reflect.DeepEqual(gotVec.StatType, vec.StatType) {
		t.Fatalf("vector StatType mismatch: got %v want %v", gotVec.StatType, vec.StatType)
	}

	if flatdata.GetFlatDataByName("characterdialogemojiexceltable") == nil {
		t.Fatal("missing characterdialogemojiexceltable in flatdata registry")
	}
	if excel.GetFlatDataByName("characterstatstransexcel") == nil {
		t.Fatal("missing characterstatstransexcel in excel registry")
	}
}

func TestIndependentSameNamedJPTables(t *testing.T) {
	t.Parallel()

	flatEmojiTable := &flatdata.CharacterDialogEmojiExcelTableDto{
		DataList: []flatdata.CharacterDialogEmojiExcelDto{
			{
				GroupID:     101,
				TargetIndex: 2,
				DialogType:  "Emoji",
				Duration:    3000,
				HideUI:      true,
				LocalizeKr:  "안녕",
				LocalizeJp:  "こんにちは",
			},
		},
	}
	flatEmojiBytes, err := flatEmojiTable.Marshal()
	if err != nil {
		t.Fatalf("marshal flatdata emoji table: %v", err)
	}
	var gotFlatEmoji flatdata.CharacterDialogEmojiExcelTableDto
	if err := gotFlatEmoji.Unmarshal(flatEmojiBytes); err != nil {
		t.Fatalf("unmarshal flatdata emoji table: %v", err)
	}
	if len(gotFlatEmoji.DataList) != 1 || gotFlatEmoji.DataList[0].LocalizeJp != "こんにちは" || !gotFlatEmoji.DataList[0].HideUI {
		t.Fatalf("unexpected flatdata emoji row: %+v", gotFlatEmoji.DataList)
	}

	excelEmoji := &excel.CharacterDialogEmojiExcelDto{
		GroupID:              202,
		TargetIndex:          5,
		DialogType:           "Voice",
		Duration:             1500,
		DurationAdd:          250,
		HideUI:               false,
		LocalizeKr:           "kr",
		LocalizeJp:           "jp",
		VoiceID:              []uint32{11, 22},
		CharacterID:          10001,
		CostumeUniqueID:      20002,
		DisplayOrder:         3,
		CollectionVisible:    true,
		CvCollectionType:     flatdata.CVCollectionTypeCVNormal,
		CvUnlockScenarioType: flatdata.CVUnlockScenarioTypeMain,
		ScenarioGroupID:      30003,
		UnlockEventSeason:    40004,
		LocalizeCvGroup:      "cv_group",
	}
	excelEmojiBytes, err := excelEmoji.Marshal()
	if err != nil {
		t.Fatalf("marshal excel emoji dto: %v", err)
	}
	var gotExcelEmoji excel.CharacterDialogEmojiExcelDto
	if err := gotExcelEmoji.Unmarshal(excelEmojiBytes); err != nil {
		t.Fatalf("unmarshal excel emoji dto: %v", err)
	}
	if gotExcelEmoji.DurationAdd != 250 || gotExcelEmoji.LocalizeCvGroup != "cv_group" || !reflect.DeepEqual(gotExcelEmoji.VoiceID, []uint32{11, 22}) {
		t.Fatalf("unexpected excel emoji dto: %+v", gotExcelEmoji)
	}

	flatGachaTable := &flatdata.GachaSelectPickupGroupExcelTableDto{
		DataList: []flatdata.GachaSelectPickupGroupExcelDto{
			{
				ID:           1,
				NameKr:       "픽업",
				GachaGroupID: 77,
				CharacterID:  10099,
			},
		},
	}
	flatGachaBytes, err := flatGachaTable.Marshal()
	if err != nil {
		t.Fatalf("marshal flatdata gacha table: %v", err)
	}
	var gotFlatGacha flatdata.GachaSelectPickupGroupExcelTableDto
	if err := gotFlatGacha.Unmarshal(flatGachaBytes); err != nil {
		t.Fatalf("unmarshal flatdata gacha table: %v", err)
	}
	if len(gotFlatGacha.DataList) != 1 || gotFlatGacha.DataList[0].NameKr != "픽업" || gotFlatGacha.DataList[0].GachaGroupID != 77 {
		t.Fatalf("unexpected flatdata gacha row: %+v", gotFlatGacha.DataList)
	}

	excelGacha := &excel.GachaSelectPickupGroupExcelDto{
		ID:           9,
		GachaGroupID: 88,
		CharacterID:  20099,
	}
	excelGachaBytes, err := excelGacha.Marshal()
	if err != nil {
		t.Fatalf("marshal excel gacha dto: %v", err)
	}
	var gotExcelGacha excel.GachaSelectPickupGroupExcelDto
	if err := gotExcelGacha.Unmarshal(excelGachaBytes); err != nil {
		t.Fatalf("unmarshal excel gacha dto: %v", err)
	}
	if gotExcelGacha.ID != 9 || gotExcelGacha.GachaGroupID != 88 || gotExcelGacha.CharacterID != 20099 {
		t.Fatalf("unexpected excel gacha dto: %+v", gotExcelGacha)
	}
}
