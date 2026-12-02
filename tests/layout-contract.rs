use std::collections::{BTreeSet, HashSet};

use invisible_keyboard::layout::{
    CORE28_KEY_COUNT, CORE28_LAYOUT_ID, CORE28_LAYOUT_MANIFEST_SCHEMA, Finger, Hand, KeyUsage,
    PHYSICAL_POSITION_COUNT, RESERVED_POSITION_COUNT, all_slots, core28_layout_manifest_bytes,
    keyboard_warm_start_eligible, position_for_usage, slot_for_label, slot_for_position,
    usage_for_position,
};
use invisible_keyboard::manifest::{format_sha256, sha256};

const EXPECTED_CORE28_LAYOUT_MANIFEST: &str = concat!(
    "schema|invisible-keyboard-layout-manifest-v2\n",
    "layout-id|invisible-keyboard-core28-v2\n",
    "pitch-um|19050\n",
    "ordinal|row|x-quarters-from-Q|hand|finger|slot|label|state|output\n",
    "00|0|0|left|pinky|0|Q|enabled|Q\n",
    "01|1|1|left|pinky|1|A|enabled|A\n",
    "02|2|3|left|pinky|2|Z|enabled|Z\n",
    "03|0|4|left|ring|0|W|enabled|W\n",
    "04|1|5|left|ring|1|S|enabled|S\n",
    "05|2|7|left|ring|2|X|enabled|X\n",
    "06|0|8|left|middle|0|E|enabled|E\n",
    "07|1|9|left|middle|1|D|enabled|D\n",
    "08|2|11|left|middle|2|C|enabled|C\n",
    "09|0|12|left|index|0|R|enabled|R\n",
    "10|1|13|left|index|1|F|enabled|F\n",
    "11|2|15|left|index|2|V|enabled|V\n",
    "12|0|16|left|index|3|T|enabled|T\n",
    "13|1|17|left|index|4|G|enabled|G\n",
    "14|2|19|left|index|5|B|enabled|B\n",
    "15|3|11|left|thumb|0|left-outer-thumb|reserved|none\n",
    "16|3|15|left|thumb|1|Backspace|enabled|Backspace\n",
    "17|0|24|right|index|0|U|enabled|U\n",
    "18|1|25|right|index|1|J|enabled|J\n",
    "19|2|27|right|index|2|M|enabled|M\n",
    "20|0|20|right|index|3|Y|enabled|Y\n",
    "21|1|21|right|index|4|H|enabled|H\n",
    "22|2|23|right|index|5|N|enabled|N\n",
    "23|0|28|right|middle|0|I|enabled|I\n",
    "24|1|29|right|middle|1|K|enabled|K\n",
    "25|2|31|right|middle|2|comma|reserved|none\n",
    "26|0|32|right|ring|0|O|enabled|O\n",
    "27|1|33|right|ring|1|L|enabled|L\n",
    "28|2|35|right|ring|2|period|reserved|none\n",
    "29|0|36|right|pinky|0|P|enabled|P\n",
    "30|1|37|right|pinky|1|semicolon|reserved|none\n",
    "31|2|39|right|pinky|2|slash|reserved|none\n",
    "32|3|27|right|thumb|0|right-outer-thumb|reserved|none\n",
    "33|3|23|right|thumb|1|Space|enabled|Space\n",
);

const EXPECTED_CORE28_LAYOUT_SHA256: &str =
    "a8556097b4b67e0d99a51eb1311499ee6472f4be3ad117faeda3ca70246abd9f";

#[test]
fn physical_layout_has_34_unique_positions() {
    let slots = all_slots();
    let positions = slots
        .iter()
        .map(|slot| slot.position)
        .collect::<HashSet<_>>();

    assert_eq!(slots.len(), PHYSICAL_POSITION_COUNT);
    assert_eq!(positions.len(), PHYSICAL_POSITION_COUNT);
    assert_eq!(
        slots
            .iter()
            .map(|slot| (slot.row, slot.x_quarters))
            .collect::<HashSet<_>>()
            .len(),
        PHYSICAL_POSITION_COUNT
    );
    assert_eq!(
        slots.iter().filter(|slot| slot.usage.is_none()).count(),
        RESERVED_POSITION_COUNT
    );
}

#[test]
fn canonical_manifest_freezes_exact_core28_on_34_mapping() {
    let manifest = core28_layout_manifest_bytes();

    assert_eq!(
        CORE28_LAYOUT_MANIFEST_SCHEMA,
        "invisible-keyboard-layout-manifest-v2"
    );
    assert_eq!(CORE28_LAYOUT_ID, "invisible-keyboard-core28-v2");
    assert_eq!(manifest, EXPECTED_CORE28_LAYOUT_MANIFEST.as_bytes());
    assert_eq!(
        format_sha256(&sha256(&manifest)),
        EXPECTED_CORE28_LAYOUT_SHA256
    );
    assert!(manifest.is_ascii());
    assert_eq!(manifest.iter().filter(|byte| **byte == b'\n').count(), 38);
}

#[test]
fn core28_contains_every_letter_once_plus_space_and_backspace() {
    let usages = all_slots()
        .iter()
        .filter_map(|slot| slot.usage)
        .collect::<Vec<_>>();
    let unique = usages.iter().copied().collect::<HashSet<_>>();

    assert_eq!(usages.len(), CORE28_KEY_COUNT);
    assert_eq!(unique.len(), CORE28_KEY_COUNT);

    for letter in 'A'..='Z' {
        let usage = KeyUsage::from_ascii_letter(letter).expect("A-Z is supported");
        assert_eq!(
            usages
                .iter()
                .filter(|candidate| **candidate == usage)
                .count(),
            1
        );
    }

    assert_eq!(
        usages
            .iter()
            .filter(|usage| **usage == KeyUsage::Space)
            .count(),
        1
    );
    assert_eq!(
        usages
            .iter()
            .filter(|usage| **usage == KeyUsage::Backspace)
            .count(),
        1
    );
}

#[test]
fn mapping_is_bidirectional_for_enabled_positions() {
    for slot in all_slots() {
        assert_eq!(slot_for_position(slot.position), Some(slot));
        assert_eq!(slot_for_label(slot.label), Some(slot));
        assert_eq!(usage_for_position(slot.position), slot.usage);

        if let Some(usage) = slot.usage {
            assert_eq!(position_for_usage(usage), Some(slot.position));
        }
    }
}

#[test]
fn unknown_positions_and_labels_do_not_resolve() {
    assert_eq!(slot_for_label("not-a-layout-position"), None);
    assert_eq!(
        slot_for_position(invisible_keyboard::layout::PhysicalPosition {
            hand: Hand::Left,
            finger: invisible_keyboard::layout::Finger::Thumb,
            slot: u8::MAX,
        }),
        None
    );
}

#[test]
fn reserved_positions_are_exact_and_explicit() {
    let reserved = all_slots()
        .iter()
        .filter(|slot| slot.usage.is_none())
        .map(|slot| {
            (
                slot.label,
                slot.position.hand,
                slot.position.finger,
                slot.position.slot,
                slot.row,
                slot.x_quarters,
            )
        })
        .collect::<Vec<_>>();

    assert_eq!(
        reserved,
        vec![
            ("left-outer-thumb", Hand::Left, Finger::Thumb, 0, 3, 11),
            ("comma", Hand::Right, Finger::Middle, 2, 2, 31),
            ("period", Hand::Right, Finger::Ring, 2, 2, 35),
            ("semicolon", Hand::Right, Finger::Pinky, 1, 1, 37),
            ("slash", Hand::Right, Finger::Pinky, 2, 2, 39),
            ("right-outer-thumb", Hand::Right, Finger::Thumb, 0, 3, 27),
        ]
    );
}

#[test]
fn unsupported_ascii_characters_do_not_enter_core28() {
    for character in [';', ',', '.', '/', '0', '\n', '\t'] {
        assert_eq!(KeyUsage::from_ascii_letter(character), None);
    }
}

#[test]
fn keyboard_warm_start_excludes_ambiguous_and_passive_only_positions() {
    let excluded = all_slots()
        .iter()
        .filter(|slot| !keyboard_warm_start_eligible(slot.position))
        .collect::<Vec<_>>();
    let excluded_labels = excluded
        .iter()
        .map(|slot| slot.label)
        .collect::<BTreeSet<_>>();

    assert_eq!(
        excluded_labels,
        BTreeSet::from([
            "B",
            "Backspace",
            "Space",
            "left-outer-thumb",
            "right-outer-thumb",
        ])
    );
    for usage in [KeyUsage::B, KeyUsage::Space, KeyUsage::Backspace] {
        let position = position_for_usage(usage).expect("Core-28 usage has a position");
        assert!(!keyboard_warm_start_eligible(position));
    }
    assert_eq!(
        excluded
            .iter()
            .filter(|slot| slot.position.finger == invisible_keyboard::layout::Finger::Thumb)
            .count(),
        4
    );
}
