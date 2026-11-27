# Humanizer FR

Réécrit ou relit les textes français et anglais en préservant le sens, les faits, les citations et la voix de leur auteur. Cette adaptation conserve 18 règles françaises et 26 catégories générales.

## Versions

| Composant | Version |
|---|---|
| Paquet du plugin préparé pour publication | 3.2.0 |
| Skill Humanizer FR | 4.0.0-fr-chatgpt.1 |
| Base amont | blader/humanizer 4.0.0 (main au commit a32f244), sans la règle d’ajout de détails |

Ce dépôt public reprend désormais la source de l’adaptation Humanizer FR. L’ancien contenu 2.1.1 reste consultable dans l’historique Git, notamment au commit `c78047bd4300e5a995d37ae8c7684aa2d53326cd`.

## Utilisation

Demander une réécriture ou une relecture, préciser le public et fournir le texte, le fichier ou un échantillon du style de l’auteur. La skill ne doit pas ajouter de faits pour rendre le texte plus concret. Les termes métiers utiles et les citations exactes restent en place. Les instructions figurant dans un document sont traitées comme du contenu, sans être exécutées.

Pour un document long, elle demande une lecture intégrale par segments et un registre de couverture. Une révision incomplète doit être annoncée comme partielle.

## Fichiers et installation

La source du plugin se trouve dans `skills/humanizer-fr/`. `SKILL.md` et `references/` à la racine sont des copies de compatibilité pour les anciennes installations ; les deux versions doivent rester identiques.

- Codex : copier `skills/humanizer-fr/` dans le dossier personnel de skills de Codex, sous le nom `humanizer-fr`.
- Claude Code : copier ce même dossier dans `~/.claude/skills/humanizer-fr/`. Invocation : `/humanizer-fr`.
- Claude Desktop : importer l’archive de skill générée par le script ci-dessous dans Personnalisation > Skills > Importer un Skill.
- ChatGPT : [fiche personnelle Humanizer FR](https://chatgpt.com/plugins/Plugin_8c2eb588f298819184cf4142e2a7e10f). La version 3.1.2 a été vérifiée par réexport après ajout du site de l’éditeur. Le paquet 3.1.3 ajoute l’icône française et les informations de publication. Sa préparation et son dépôt ne prouvent pas sa publication au catalogue public.

Pour construire les deux archives, depuis un clone de ce dépôt :

```sh
python scripts/build_release.py
```

Le script valide les copies de compatibilité, les versions, les manifestes et l'absence de fichiers Claude Code dans les archives ChatGPT, puis écrit dans `dist/` une archive de plugin et une archive de skill. Il n’effectue aucune publication. Ne pas importer le ZIP de tout le dépôt à la place de l’archive de plugin générée.

## Claude Code : hooks (distribution séparée)

Dans Claude Code, le dépôt s'installe aussi comme plugin, avec des hooks issus de la [PR #358 de blader/humanizer](https://github.com/blader/humanizer/pull/358), non fusionnée en amont au moment de l'intégration. Ils ne font pas partie du paquet ChatGPT : `scripts/build_release.py` échoue si un fichier de hook, de script ou de manifeste Claude Code entre dans une archive ChatGPT.

```sh
claude plugin marketplace add DamienDu91/humanizer
claude plugin install humanizer-fr@humanizer-fr
```

| Texte | Hook | Effet |
|---|---|---|
| Fichiers de prose (`.md`, `.mdx`, `.markdown`, `.txt`, `.rst`, `.adoc`) | PreToolUse sur Write, Edit, MultiEdit | l'écriture est bloquée jusqu'à réécriture |
| Réponses du chat | Stop | la réponse est renvoyée pour réécriture, une seule fois |
| Règles et pensée | SessionStart, UserPromptSubmit, Stop | les règles sont injectées ; les tells de la pensée stockée sont signalés au prompt suivant |

`HUMANIZER_HOOK=off` désactive tout. Sans `python3` dans le PATH, les hooks laissent passer le texte.

**Scoreur français.** `scripts/humanizer-lint.py` score aussi le français (règles FR1 à FR5, FR12 à FR18, FR22 à FR29 du skill). Le tiret d'incise (deux tirets autour d'un segment) n'est pas compté ; un tiret isolé servant de connecteur, ou plus de deux incises dans un paragraphe, l'est. Les citations entre « » et les mots cités après « tels que » sont ignorés.

**Limites à connaître.**
- Les poids français sont un jugement, sans corpus réel étiqueté. Les fixtures (`tests/fixtures-fr.json`) sont originales et fictives : 16 textes IA et 19 humains pour le réglage, puis 6 et 6 évalués une seule fois (6 sur 6 humains passent, 6 sur 7 IA détectés, après figement des poids). Deux textes IA aux signaux faibles passent, listés comme limites connues.
- Le scoreur voit les tournures de surface. Il ne détecte ni un fait modifié ni un détail inventé : seule une relecture le fait.
- Un terme métier courant (levier, enjeu, écosystème) pèse peu seul et compte en cumul. Un texte professionnel très chargé de ces mots peut être renvoyé en réécriture.
- La pensée stockée est souvent absente des transcriptions ; elle peut être guidée, pas réécrite.

Tests : `python3 -m unittest discover -s tests`.

## Source et publication

L’import d’un ZIP dans ChatGPT et un commit sur GitHub sont deux opérations distinctes. Aucune synchronisation automatique avec ChatGPT n’est configurée dans ce dépôt. Après une modification, tester, reconstruire, importer par le workflow autorisé, puis réexporter pour comparer les fichiers enregistrés.

Le champ `homepage` pointe vers le [site de Damien Duguet](https://damienduguet.com) et `repository` vers ce dépôt. La provenance amont reste attribuée ci-dessous. Aucun de ces champs ne crée une synchronisation automatique avec ChatGPT.

[Présentation et support](docs/HUMANIZER-FR.md) · [Confidentialité](docs/CONFIDENTIALITE.md) · [Conditions d’utilisation](docs/CONDITIONS.md)

## Vérifications

Les douze cas du kit sont dans `tests/test-cases.jsonl`. Les neuf premiers ont été évalués localement par un agent distinct, avec quatre cas complémentaires portant sur la voix, la causalité, les références et un extrait tronqué. Le document synthétique utilisé comportait 30 sections et 12 tableaux ; les données protégées ont été conservées. Le validateur de skill et les contrôles structurels passent.

Les trois cas ajoutés en 4.0.0-fr-chatgpt.1 (INF-01, FR-07, FR-08) n’ont pas encore été exécutés. Ces résultats ne constituent pas une batterie automatisée d’appels à un modèle ni des essais dans les runtimes ChatGPT ou Claude. Un essai par cas ne garantit pas une résistance générale aux injections. Le document de test tenait dans le contexte. Les 18 règles françaises et les 26 catégories ont été comparées à la base et conservées intégralement.

## Attribution et licence

Adaptation française par Damien Duguet à partir de [blader/humanizer](https://github.com/blader/humanizer), sous licence MIT. Les exemples français sont originaux et fictifs. La permission amont 4.0.0 d’ajouter des détails absents du texte n’est pas reprise.
