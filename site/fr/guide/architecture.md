# Fonctionnement {#architecture}

Un SMS de paiement peut contenir la fin d’un numéro de carte, un code et une durée. OtpXtract examine les mots autour de chaque nombre pour choisir lequel proposer. Les quatre SDK embarquent le même modèle et fonctionnent hors ligne.

## Du message à la décision {#pipeline}

1. **Normalisation.** L’analyse HTML en flux ignore les scripts, les styles et les blocs cachés tout en conservant les indices de mise en forme. Les tables Unicode 15.1 convertissent 68 blocs de chiffres décimaux en ASCII et conservent les positions d’origine.
2. **Recherche des candidats.** Le moteur reconnaît les chiffres groupés et les codes alphanumériques. L’algorithme d’Aho–Corasick repère des termes comme « code » et « commande ». Des règles structurelles écartent les nombres dans les URL, les dates et les références.
3. **Évaluation.** Le modèle évalue 48 caractéristiques entières avec 72 arbres de décision. Les scores en virgule fixe Q10 et les tables intégrées assurent une comparaison indépendante de la version Unicode du système.
4. **Décision.** Le moteur vérifie l’association WebOTP, les seuils et l’écart entre les candidats. Plusieurs codes fortement probables peuvent entraîner un rejet. Utilisez [analyze](./api#analysis) pour connaître le motif.

## Le modèle `.otpx` {#model}

Le modèle occupe 21,7 Kio ou 12,6 Kio avec gzip. Le fichier utilise l’ordre petit-boutiste et un contrôle CRC-32. `CANN` contient les tables Unicode, `LEXI` le vocabulaire, `FEAT` les caractéristiques, `TREE` les arbres et `DECI` les seuils. La section facultative `meta` indique la provenance.

[Spécification](https://github.com/hhshii/OtpXtract/blob/main/spec/SPEC.md) · [Format binaire](https://github.com/hhshii/OtpXtract/blob/main/spec/FORMAT.md) · [Performances](../benchmark)
