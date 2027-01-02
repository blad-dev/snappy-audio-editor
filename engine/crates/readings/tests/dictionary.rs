//! With the real dictionary, where there is one (SNAPPY_IPADIC: its system.dic.zst).

use std::path::Path;

use snappy_readings::{Japanese, Part};

fn shown(parts: &[Part]) -> String {
    let one = |part: &Part| match &part.reading {
        Some(reading) => format!("{}[{reading}]", part.text),
        None => part.text.clone(),
    };
    parts.iter().map(one).collect()
}

#[test]
fn everyday_sentences_are_read_as_people_read_them() {
    assert!(Japanese::load(Path::new("/nowhere")).is_err());
    let Some(file) = std::env::var_os("SNAPPY_IPADIC") else {
        eprintln!("skipped: SNAPPY_IPADIC says where the dictionary lies");
        return;
    };
    let reader = Japanese::load(Path::new(&file)).unwrap();
    for (text, wanted) in [
        (
            "昨日友達と映画を見に行った。",
            "昨日[きのう]友達[ともだち]と映画[えいが]を見[み]に行[い]った。",
        ),
        (
            "会議を行った後で昼ご飯を食べた。",
            "会議[かいぎ]を行[おこな]った後[あと]で昼[ひる]ご飯[はん]を食[た]べた。",
        ),
        ("一人で日本に来ました。", "一人[ひとり]で日本[にほん]に来[き]ました。"),
        ("二人は公園で会った。", "二人[ふたり]は公園[こうえん]で会[あ]った。"),
        (
            "七月二十日は私の誕生日です。",
            "七月[しちがつ]二十日[はつか]は私[わたし]の誕生[たんじょう]日[び]です。",
        ),
        (
            "その人の遠慮と本名。",
            "その人[ひと]の遠慮[えんりょ]と本名[ほんみょう]。",
        ),
        (
            "カタカナとかな\nと English 20点",
            "カタカナとかな\nと English 20点[てん]",
        ),
        ("", ""),
    ] {
        let parts = reader.read(text);
        assert_eq!(shown(&parts), wanted);
        assert_eq!(parts.iter().map(|part| &*part.text).collect::<String>(), text);
    }
}
