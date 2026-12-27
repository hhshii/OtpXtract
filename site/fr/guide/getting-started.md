<script setup>
import SdkTabs from '@theme/components/SdkTabs.vue'
</script>

# Démarrage rapide {#getting-started}

Transmettez à OtpXtract le texte d’un SMS, d’une notification ou d’un e-mail pour obtenir un code à proposer à l’utilisateur. L’appel synchrone fonctionne hors ligne. Votre application fournit le texte et décide quand remplir le champ.

## Installation et exécution {#install}

<SdkTabs guide>

<!-- @include: @/.vitepress/snippets/sdks.md -->

<template #typescriptGuide>

Pour le navigateur, placez l’exemple dans le fichier d’entrée de Vite ou webpack. Avec Node.js, enregistrez-le dans `demo.mjs` puis lancez `node demo.mjs`.

</template>

<template #swiftGuide>

Pour une installation locale, décompressez les sources dans le dossier `OtpXtract` à côté de `Package.swift`. Ajoutez `.package(path: "OtpXtract")` à `dependencies` et le produit suivant aux dépendances de la cible.

```swift
.product(name: "OtpXtract", package: "OtpXtract")
```

Exécutez l’exemple dans `main.swift` d’une cible exécutable.

</template>

<template #pythonGuide>

Enregistrez l’exemple dans `demo.py` et lancez `python demo.py`.

</template>

<template #kotlinGuide>

Ajoutez `includeBuild` au fichier de configuration à la racine et `implementation` aux dépendances du module de l’application. Synchronisez Gradle et lancez `Main.kt` sur la JVM ou appelez `extractCode` depuis Android.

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

Pour une extension ou un Worker traitant du texte brut, importez `extractCode` depuis `otpxtract/code`. Pour les e-mails HTML et les résultats structurés, utilisez `otpxtract`. Les deux modules embarquent le modèle et fonctionnent hors ligne.

Swift, Kotlin et Python utilisent le même modèle. À version et options identiques, réutilisez les mêmes messages de test pour vérifier les décisions sur chaque plateforme. [Comparer la précision et la latence](../benchmark).
