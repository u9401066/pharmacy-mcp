"""TW Core 1.0.0 partial TFDA terminology. Recheck with scripts/tw_core_replay.py."""

from hashlib import sha256

CODE_VERSION = "2024-06-20"
CODESET_SHA256 = "4031fdc8e0892603c7a160805c8ddc7e4144ffdcc048fc7879c8e954faa6e55b"
DISPLAY_SHA256 = {
    "內衛成製字第000012號": "2f997fc1b6028ccb03329b995c518d28a19fdd659f70d1051aba1cc388298a0e",
    "內衛成製字第000029號": "4989a3bdcda48617c12c22a7e20a4343c6a4cbd3bdfcc1ec1b8928bce22715b8",
    "內衛成製字第000030號": "d5b44c600abb48ef0fddf790fbec9d223d01c6dfb177a12ab512695aa1aee2c4",
    "內衛成製字第000038號": "15a56a25cc7513b8765e3bb043776fa69c3b6f96464731eca6117ff53f7a6d6b",
    "內衛成製字第000039號": "d04b11e6a2059bbf5e76927d0a4fc8b36fdd28f6f51ff562de47974c425f7d2a",
    "內衛成製字第000040號": "45dd4e4090407c98b21512f92fa2c622d87a42876331e375d1f85954dd00bf19",
    "內衛成製字第000041號": "a93096ff63e9dee0f78b33972533492ace23cd85ed573d054a7a918e04666337",
    "內衛成製字第000042號": "2003ef89fb78f5610f99a3a3c4f9fb7ee9cc83e5076809baa2052300da628121",
    "內衛成製字第000043號": "69090a02d1d893cdd4351856fb81272c61c401a7fcda81f4a98f04532e10b579",
    "內衛成製字第000044號": "7662429fe9be3c4d9726eef151305c98e85d7babd6b9c32281870c8f65070752",
    "內衛成製字第000049號": "340512542ae45f40c53c52c00474e98af6a286013bce6c716162d7013ed6d2cd",
    "內衛成製字第000050號": "723781b5f466887bf17c39d28c69b5d4aa007d40e6d090c23c19cb7ca68b68d5",
    "內衛成製字第000053號": "239339532a5c242750d0eeb2fa24326a6ad69607e062f301e48fb02df9879ccf",
    "內衛成製字第000061號": "b97e517467365015ba56b98de375edcb0e9fb9f298d322dad6a04dc10a8f54f3",
    "內衛成製字第000062號": "2199174b34a54572e57c86e868944e302274fd87b7b7fa391bf4ffb3175d6605",
    "內衛成製字第000075號": "6ff56723aa2ce8302fec2bc15a8e647076bf8d7f6e1fa364962aae067b1c942d",
    "內衛成製字第000076號": "5261ff2134354e0afb208a0e43f72a2fd66a2facfb78974f4e4ab67328969d00",
    "內衛成製字第000077號": "fc654618dbfdd7b2bd8660f90a58f7a807b2b928436f1f0150bb33350fc1be7d",
    "內衛成製字第000078號": "6bf028856c7f6d9ac280a6afd5b82b8fbb326c3bd6d38a8247ae4501e2a94b45",
    "內衛成製字第000080號": "c41f7c11cf202ed1ff4ef807a4f4ac8106d2704d39a3117ae5999a12cd5a7db6",
    "內衛成製字第000083號": "52c0d7763e92ba88cf71ae76d22c6b26703250df02f608850c641b7f699bbf97",
    "內衛成製字第000093號": "4c62dd795d85d30f391986eb91dddcae0b29687b13353ee1747ee35c3fa0e14b",
    "內衛成製字第000103號": "6ebadd948ee10b5287a4bf43c9aa780a7eaabb74a053fa5b82e0da6aab2de714",
    "內衛成製字第000104號": "4712dedb2f2739bd85c37c7e8effbf7c529cc22302e72e7af1d569552ded99f9",
    "內衛成製字第000107號": "662861b452eb05600ad092b6a8e354dfffb9562ca49b5ef4197161974e1b8acf",
    "內衛成製字第000112號": "22948d248b6f88434d509777b931b607558810ee4efd7952868a88f9f0dbd45e",
    "內衛成製字第000114號": "d7c45de119fd092eb1ae7bf34462cb46289240b4c7b62c6f20921970e83d6a69",
    "內衛成製字第000115號": "c73028f43c3c789857498ea4f3433ef6e5020523ea5b88fb245d087757368e59",
    "內衛成製字第000122號": "9856527300e6f2a810527f8f0ee55c99eaaf79dc8e55183f7cba2b9c7b94fb14",
    "內衛成製字第000133號": "fbefa4f03f9d1754c008004705f500e742ae183c7e15b032b14dfc137e196167",
    "衛署藥輸字第025485號": "2d99cf940b9ed4bb953d4c5cf120700da3b49e7c7315adae7ec50820a600c9c5",
    "衛署藥輸字第005728號": "29846f2e2b7d1888fd09c07ada6d60d657e2c73a1c412abcab6e6ab0669d9f51",
    "內衛藥製字第006008號": "b47786970c4ba4b862ccf924b198005520ec7307b6fd71b33fff8f3f8aad8255",
    "衛部菌疫輸字第001080號": "6dfa0566e098a7874fc7b6ed2d9479930c2db7c29f41d93842599abfa75c042b",
}


def label_match(permit: str, display: str) -> str:
    """Compare only after exact permit resolution. Never fold a drug name into an ID."""
    digest = DISPLAY_SHA256.get(permit)
    if digest is None:
        return "outside_ig_subset"
    if sha256(display.encode()).hexdigest() == digest:
        return "exact"
    if sha256(display.replace("－", "-").encode()).hexdigest() == digest:
        return "hyphen_width"
    return "display_conflict"
