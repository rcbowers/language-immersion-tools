"""Pinned language packs: name -> (commit, ((file, bytes, SHA-256), ...)).

OPUS-MT models (University of Helsinki, CC-BY 4.0 / Apache 2.0) converted to CTranslate2 int8,
from https://huggingface.co/manancode. Left out because their results are much worse than
Google's, above all for single words: opus-mt-en-jap and opus-mt-en-zh.
"""

PACKS: dict[str, tuple[str, tuple[tuple[str, int, str], ...]]] = {
    "opus-mt-en-es": ("48e9476d8298d0b29f2f1d315a3e650399ae5abc", (
        ("config.json", 223, "8f6496adfc930cbfecbe8281112197705c488fab47d34b4829b06d7f478909af"),
        ("shared_vocabulary.json", 1276136, "040e48c9d00734f48506e052695837720bd1f6aa01c70636cde83038362baf19"),
        ("source.spm", 801636, "4dd547c24816a335e7b0b2e63376a8f1b3cbfc671eda5ab808dd44fdadaa8791"),
        ("target.spm", 825924, "e236ee6d866b635c0142114f8647f39831f9d92534aa2aad75c942f6a78ad0e3"),
        ("model.bin", 79567635, "30c5c2de08329c61860777fbe471e2dd413f64adbde543b2848b5ac3b5d6f865"),
    )),
    "opus-mt-en-fr": ("0f178fafba1269d603f365850c5b891e72a59db4", (
        ("config.json", 223, "8f6496adfc930cbfecbe8281112197705c488fab47d34b4829b06d7f478909af"),
        ("shared_vocabulary.json", 1052697, "a157eb51a42817dd1ae4bc46cecf66e591ab32641df936da292bd09f2728631b"),
        ("source.spm", 778395, "173e9f493a668fe396d599e28d414a201193094e6ffd7a4678e5aab0f6d3d838"),
        ("target.spm", 802397, "78d0e717c77053f1c4b856d8661d9cb87c64f083a35418c087b9146300e4f585"),
        ("model.bin", 76714395, "236b63e3029611a328693d704067ebdd75b800e5b3011cdec3dad4287fd29a36"),
    )),
    "opus-mt-en-it": ("50d67d1ceac4d3a35746c053a546f07f6eff9976", (
        ("config.json", 223, "8f6496adfc930cbfecbe8281112197705c488fab47d34b4829b06d7f478909af"),
        ("shared_vocabulary.json", 1962501, "7b6e620b328335c4ed0e1d923fa2374f4caf004425008502aab3bf336deecc47"),
        ("source.spm", 789468, "2efff2c37e51842c2817a6770280979b5dd803cebbe2928e576d42a888f89537"),
        ("target.spm", 813725, "ef5b179cd5933782af78595099807b5c0156bd67665e4c3af425c7aec6d02d34"),
        ("model.bin", 87385315, "6d6e83c47a455568bbe89d10184dc8093b6761d7b13545c2cd07ec080e42b68e"),
    )),
    "opus-mt-es-en": ("3fbfc5fd9e7a1c3fbf35589ece9ecaf5476737f7", (
        ("config.json", 223, "8f6496adfc930cbfecbe8281112197705c488fab47d34b4829b06d7f478909af"),
        ("shared_vocabulary.json", 1276136, "040e48c9d00734f48506e052695837720bd1f6aa01c70636cde83038362baf19"),
        ("source.spm", 825924, "e236ee6d866b635c0142114f8647f39831f9d92534aa2aad75c942f6a78ad0e3"),
        ("target.spm", 801636, "4dd547c24816a335e7b0b2e63376a8f1b3cbfc671eda5ab808dd44fdadaa8791"),
        ("model.bin", 79567635, "44c5adc2c680f27c14c991e5ab7f74f38b41597153f7123bc8f6455f09a3b38b"),
    )),
    "opus-mt-es-fr": ("f30c9a3772d27f77beb2fdb9a00c175e12912aae", (
        ("config.json", 223, "8f6496adfc930cbfecbe8281112197705c488fab47d34b4829b06d7f478909af"),
        ("shared_vocabulary.json", 1974696, "a00793eeb660d0b49ef97b3781cf70140ddbdf41fe79014237e5a4800d97c4da"),
        ("source.spm", 818689, "0807c7b3dabe387a083700920a4b406c7656db09922bf934c25c2fab24706c4d"),
        ("target.spm", 811963, "74ffc930c4af87e3bdec6dde479eb36f05152e1a657ec65dfb923baf4b5d27a9"),
        ("model.bin", 84674555, "26120c6586c7a6c2c0fe8ef733a3acc84b9581c1c5c0953b4c02d2e3b096f164"),
    )),
    "opus-mt-es-it": ("e5749bdb7281c898e6b6a670072bd0b0491eb386", (
        ("config.json", 223, "8f6496adfc930cbfecbe8281112197705c488fab47d34b4829b06d7f478909af"),
        ("shared_vocabulary.json", 1132274, "d775e6f33c31f1c8a41e34785240b53f214be9293c7e9e585bf6db81e4792a97"),
        ("source.spm", 818750, "65513650404974598f0fb0a3156a243c12ad57c38fcc3367c2c6aef7ed4d3865"),
        ("target.spm", 813114, "03264679b2a1831b20d3ef2cc946ac99e3acab74ad965d77c637e8253ea30cd3"),
        ("model.bin", 76463235, "fde02088bd64c8d182c182d00fdaa1b7e947226abed91bcaca428c852e367fb2"),
    )),
    "opus-mt-fr-en": ("bc6e31a3c68b52f5b87a5a00707a9c7c0c7c3a8c", (
        ("config.json", 223, "8f6496adfc930cbfecbe8281112197705c488fab47d34b4829b06d7f478909af"),
        ("shared_vocabulary.json", 1052697, "a157eb51a42817dd1ae4bc46cecf66e591ab32641df936da292bd09f2728631b"),
        ("source.spm", 802397, "78d0e717c77053f1c4b856d8661d9cb87c64f083a35418c087b9146300e4f585"),
        ("target.spm", 778395, "173e9f493a668fe396d599e28d414a201193094e6ffd7a4678e5aab0f6d3d838"),
        ("model.bin", 76714395, "8c070c110a94dca4693be7c93ecbfdd09bce99eefbf902b1e7b45cbea2a10fd4"),
    )),
    "opus-mt-fr-es": ("27de8473240a9e487c3f366604e679817dedef72", (
        ("config.json", 223, "8f6496adfc930cbfecbe8281112197705c488fab47d34b4829b06d7f478909af"),
        ("shared_vocabulary.json", 1974696, "a00793eeb660d0b49ef97b3781cf70140ddbdf41fe79014237e5a4800d97c4da"),
        ("source.spm", 811963, "74ffc930c4af87e3bdec6dde479eb36f05152e1a657ec65dfb923baf4b5d27a9"),
        ("target.spm", 818689, "0807c7b3dabe387a083700920a4b406c7656db09922bf934c25c2fab24706c4d"),
        ("model.bin", 84674555, "487a22a8902b4b2c2180cfa2c9a8bbaaad82a9a2e2369962aa7b4858d53da3c2"),
    )),
    "opus-mt-it-en": ("485d94b5f620fe4e20b2b0c5a84ad0debb5528c1", (
        ("config.json", 223, "8f6496adfc930cbfecbe8281112197705c488fab47d34b4829b06d7f478909af"),
        ("shared_vocabulary.json", 1979039, "493ed8b6729325acf56272e0fd96fc2e5db6a098e85b5240e08b6288c5d1d1d4"),
        ("source.spm", 813709, "1bd307e2756991d470e4b40172147f7889b46a323b1a9a2150e66274825b1f21"),
        ("target.spm", 789549, "5d0ea845f1daa59c379e797de366607b75594935f7c6d476c933e527bf25e0a8"),
        ("model.bin", 87564195, "a9e2a6f326679be7f1ed1cebfa070bbc2e78cca6930c12480d82f2e6ca0a7fb2"),
    )),
    "opus-mt-it-es": ("0c5e263fb442186b1490f34529fb13a5cac099ce", (
        ("config.json", 223, "8f6496adfc930cbfecbe8281112197705c488fab47d34b4829b06d7f478909af"),
        ("shared_vocabulary.json", 1132274, "d775e6f33c31f1c8a41e34785240b53f214be9293c7e9e585bf6db81e4792a97"),
        ("source.spm", 813114, "03264679b2a1831b20d3ef2cc946ac99e3acab74ad965d77c637e8253ea30cd3"),
        ("target.spm", 818750, "65513650404974598f0fb0a3156a243c12ad57c38fcc3367c2c6aef7ed4d3865"),
        ("model.bin", 76463235, "2419888f825253b924b39871f05779327cb1bc0d9a1766b44579133a417f714c"),
    )),
    "opus-mt-it-fr": ("2dd1faabd8bbdd656e28630a4290ce1047211d51", (
        ("config.json", 223, "8f6496adfc930cbfecbe8281112197705c488fab47d34b4829b06d7f478909af"),
        ("shared_vocabulary.json", 1131609, "78f4632283553588df9bc5f00ad04a4f795d6b2523acdcfee0a9700461699da9"),
        ("source.spm", 813967, "7bdce190b91dcd93a386b7f584dbed229fa78a89d16ed0742ad1f348d9082005"),
        ("target.spm", 813389, "d542c26fcaf398aa4333e92ac391c2a744586a1b1a19cfa9f557064d0555910f"),
        ("model.bin", 76629635, "362a270f1e2011ab5528d10d5e9142b28ffc71de69d72f695c7a0997359a4eb1"),
    )),
    "opus-mt-ja-en": ("89b46f941b38214da7155957c79598e38cef026d", (
        ("config.json", 223, "8f6496adfc930cbfecbe8281112197705c488fab47d34b4829b06d7f478909af"),
        ("shared_vocabulary.json", 1208862, "c6e7f9988e5fe15c59ed331ce2d7c3dd551e70add8efc09f839f5a48168da4d6"),
        ("source.spm", 781853, "d0b5c3b10b5959f056ff2c86e2f2356129242ff1fc72d3a4a34d6a8c0eee4e57"),
        ("target.spm", 801883, "35d89c704e270d441fade716a3931d49c43179400682edcca7f180694982a2f6"),
        ("model.bin", 77339435, "94ea549b9aaca8b4899d8406f8323c1c558874534ba629659af9874c63bbdf63"),
    )),
    "opus-mt-ja-es": ("98a999aae91e60b208fa982d1dcbc9b063c7d1ec", (
        ("config.json", 223, "8f6496adfc930cbfecbe8281112197705c488fab47d34b4829b06d7f478909af"),
        ("shared_vocabulary.json", 1284846, "1871ffe49825d8fced03795e2de906c6a872ac6b6d0815186d6c0ad45e19d48a"),
        ("source.spm", 787910, "15b2cf3eb78a63770f22f84c4530d75fd8c35709fcb7155df2ec6a38952f79e2"),
        ("target.spm", 829324, "981ffc3205f62084cd5b0d6db0f110c2cfa17a3d8822d6708582998308f298f4"),
        ("model.bin", 77964475, "06f2846be56584cbfe30c20d2c860666dd797db78a4b88f2b60f149c558aa914"),
    )),
    "opus-mt-ja-fr": ("d19d96ca27bea22b13e863e8184c5372eb9bc437", (
        ("config.json", 223, "8f6496adfc930cbfecbe8281112197705c488fab47d34b4829b06d7f478909af"),
        ("shared_vocabulary.json", 1294209, "0139db5794bd63733c21e7ac5beed4cdfc1fa70e56e0db8bef123ec7f329bbcf"),
        ("source.spm", 788443, "b568020ecc40d8af58d32d009fcf0006e24d8e7328103c2a0ab30bd004b16238"),
        ("target.spm", 828224, "be498a191090754bbd4b10eae825d266b8c9badfadf1f00da49c6f802eca7e53"),
        ("model.bin", 77950435, "e7c1bf49b9c41d403692cd613bc0e6eacea5d186c8c565992b6d23bab2f3e8c7"),
    )),
    "opus-mt-ja-it": ("85a06d850d90c7267bedc882be7294dfe71ddbe8", (
        ("config.json", 223, "8f6496adfc930cbfecbe8281112197705c488fab47d34b4829b06d7f478909af"),
        ("shared_vocabulary.json", 1404705, "607df52524bf62e78f661e4d7942ee31550211e88573ad457d8331acdf3f30b6"),
        ("source.spm", 833882, "26069b04d17c53c26323084a4748c853d367a57016246696ad59dc59a892384e"),
        ("target.spm", 831832, "ed72887f824def370959c7a6c2b8ef9387868f7b57540374f702e0919abf4a3f"),
        ("model.bin", 79567635, "b1d113614ef421bb80bf370499a32b913dce06585594643f91334a6ec9710381"),
    )),
    "opus-mt-zh-en": ("24621513485fbbf1328d3b7dc35ebfc5a6dac98f", (
        ("config.json", 223, "8f6496adfc930cbfecbe8281112197705c488fab47d34b4829b06d7f478909af"),
        ("shared_vocabulary.json", 1303998, "acbf13516c56af2bb78ebdb770c2e4648fd8232ddd17af75298119cbfa7ee33d"),
        ("source.spm", 804677, "e27a3a1b539f4959ec72ea60e453f49156289f95d4e6000b29332efc45616203"),
        ("target.spm", 806530, "6a881f4717cd7265f53fea54fd3dc689c767c05338fac7a4590f3088cb2d7855"),
        ("model.bin", 79567635, "e4955858cae9542bef37424a9b79720e3db2f32501fe62264c0cd3eac6319777"),
    )),
    "opus-mt-zh-it": ("8742af9c08459aa5ef596271f812d6df01062bd7", (
        ("config.json", 223, "8f6496adfc930cbfecbe8281112197705c488fab47d34b4829b06d7f478909af"),
        ("shared_vocabulary.json", 1219123, "3d4151912dcf95441a082fb2af8a519d8a6a062403d0d3baba385ed34c38b26c"),
        ("source.spm", 748401, "fe4a2087aaad5e531bf621d74beddcb235f6e2a2a024e2312f1aacb701f55646"),
        ("target.spm", 823978, "5976c370cd0901ec504c5e96f1de9c942c2d8151d8a8c24f475eae64587ef384"),
        ("model.bin", 79567635, "b0836d2a1ee40c2cba690bd53d3e71f0c65b9ef31b3baa5580c44c119a9e7293"),
    )),
}
