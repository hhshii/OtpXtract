<script setup>
import SdkTabs from '@theme/components/SdkTabs.vue'
</script>

# Démarrage rapide {#getting-started}

Transmettez à OtpXtract le texte d’un SMS, d’une notification ou d’un e-mail pour obtenir un code à proposer à l’utilisateur. L’appel synchrone fonctionne hors ligne. Votre application fournit le texte et décide quand remplir le champ.

## Installation et exécution {#install}

<SdkTabs guide>

<!-- @include: @/.vitepress/snippets/sdks.md -->

<template #typescriptGuide>

Enregistrez l’exemple dans `demo.mjs` et lancez `node demo.mjs`.

</template>

<template #swiftGuide>

Dans Xcode, ajoutez l’URL du dépôt dans **Package Dependencies** et associez `OtpXtract` à la cible de votre application. Avec SwiftPM, ajoutez la déclaration ci-dessus à `dependencies` dans `Package.swift` et le produit suivant aux dépendances de la cible.

```swift
.product(name: "OtpXtract", package: "OtpXtract")
```

Exécutez l’exemple dans `main.swift` d’une cible exécutable.

</template>

<template #pythonGuide>

Avant l’installation, mettez pip à jour dans un environnement virtuel avec `python3 -m pip install -U pip`. Enregistrez l’exemple dans `demo.py` et lancez `python3 demo.py`.

</template>

<template #kotlinGuide>

Enregistrez l’exemple dans `demo.kts` et lancez `kotlinc -classpath otpxtract.jar -script demo.kts`. Pour Android, placez le JAR dans `app/libs/` et ajoutez `implementation(files("libs/otpxtract.jar"))` à `dependencies` dans le fichier `build.gradle.kts` de l’application.

</template>

</SdkTabs>

## Traiter le résultat {#result}

Le résultat est `"482910"`. Les espaces sont supprimés et les zéros initiaux sont conservés. Gardez le code sous forme de chaîne pour le proposer à l’utilisateur.

Un numéro de commande comme celui de `Your order #918273 has shipped.` renvoie `null` (`nil` en Swift, `None` en Python). Laissez le champ disponible pour la saisie manuelle. Seule la décision `accept` produit un code.

## Choisir une API {#choose}

| Besoin | Fonction |
| --- | --- |
| Extraire le code à proposer | `extractCode` / `extract_code` |
| Obtenir le service, le domaine ou la durée de validité en secondes | `extract` |
| Analyser le HTML d’un e-mail | `extractHtml` / `extract_html` |
| Consulter la décision et ses motifs | `analyze` |

[Testez les exemples](./examples) ou consultez les options et les types de retour dans la [référence de l’API](./api).

## Choisir le bon module {#integration}

Pour une extension ou un Worker traitant du texte brut, importez `extractCode` depuis `otpxtract/code` (27,0 Kio avec gzip). Si votre messagerie traite aussi du HTML, choisissez `otpxtract` (36,4 Kio avec gzip). Les deux modules embarquent le modèle et fonctionnent hors ligne dès le premier appel.

Swift, Kotlin et Python utilisent le même modèle. À version et options identiques, réutilisez les mêmes messages de test pour vérifier les décisions sur chaque plateforme. [Comparer la précision et la latence](../benchmark).
