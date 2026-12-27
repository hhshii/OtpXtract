<!-- @include: @/.vitepress/snippets/examples.md -->

# Exemples {#examples}

Choisissez un scénario ou un exemple parmi 30 langues et systèmes d’écriture. Modifiez le texte pour tester le SDK TypeScript dans cet onglet. Ouvrez **Voir l’analyse** pour consulter le résultat, les motifs et les scores.

<OtpPlayground ref="demo" :samples="samples" detailed />

## Cas à tester {#cases}

| Exemple | Résultat attendu |
| --- | --- |
| <button type="button" class="try-example" @click="demo.selectExample('card')">Fin du numéro de carte</button> | Ignore `4321` et renvoie `904812`. |
| <button type="button" class="try-example" @click="demo.selectExample('alpha')">Lettres et chiffres</button> | Convertit `4F8B-2C1A` en `4F8B2C1A`. Désactivez les codes alphanumériques pour comparer. |
| <button type="button" class="try-example" @click="demo.selectExample('unicode')">Chiffres arabes orientaux</button> | Convertit `٠٥١٧٣٢` en `051732` en conservant le zéro initial. |
| <button type="button" class="try-example" @click="demo.selectExample('bare')">Chiffres seuls</button> | `482910` seul donne `null` jusqu’à ce que vous autorisiez les chiffres seuls. |
| <button type="button" class="try-example" @click="demo.selectExample('order')">Numéro de commande</button> / <button type="button" class="try-example" @click="demo.selectExample('door')">Code d’entrée</button> / <button type="button" class="try-example" @click="demo.selectExample('multiple')">Deux codes</button> | Le numéro de commande, le code d’entrée et les deux codes concurrents donnent chacun `null`. |

## Lire le domaine et la durée de validité {#webotp}

La dernière ligne associe le code à `github.com`. La durée `600` est en secondes. Vérifiez que le domaine correspond à celui de votre application avant de proposer le code.

<!-- @include: @/.vitepress/snippets/webotp.md -->

## Extraire le code d’un e-mail HTML {#html}

Passez directement le code source. L’analyse ignore le `999111` masqué et extrait le `739205` visible sans afficher l’e-mail.

<!-- @include: @/.vitepress/snippets/html.md -->

## Traiter un message ambigu {#uncertain}

Le message contient un candidat mais le contexte est insuffisant. `analyze` renvoie `uncertain`. Demandez confirmation à l’utilisateur. Le texte masqué remplace le candidat par `⟦C1⟧` et les autres chiffres décimaux par des zéros.

<!-- @include: @/.vitepress/snippets/review.md -->

[Installer le SDK](./getting-started#install) · [Options et valeurs de retour](./api)
