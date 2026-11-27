# Changelog

## Plugin 3.2.0 / skill 4.0.0-fr-chatgpt.1

- Rebase sur blader/humanizer 4.0.0 (main au commit a32f244, 27/11/2026). Les 18 règles françaises et les 26 catégories générales restent identiques.
- Repris de l'amont : texte informel non sur-édité (un seul tell ne suffit pas, hors résidu de chatbot) ; clôture « Au final / En somme » qui répète un verdict ; « la partie » comme mise en scène (équivalents français ajoutés à FR4, sans source amont) ; notes adressées à « l'IA » traitées comme matière ; « -ing riders » renommé « shallow -ing phrases » ; formule simple de réponse et salutations antérieures aux chatbots ; texte antérieur au 30 novembre 2022 non écrit par IA ; réserve sur la variabilité des signaux selon le modèle (El Attar et al., arXiv:2606.04177).
- Non repris : la règle 4.0.0 qui autorise à ajouter un détail « que l'on sait vrai », et les exemples After amont qui ajoutent des faits absents du Before (largeur de la rivière Haolai, interview inventée). La règle anti-invention de ce fork et le test FR-05 priment.
- Non repris : les hooks de la PR amont #358 (Claude Code uniquement, non fusionnée, scoreur calibré sur l'anglais). Voir README amont avant toute adoption.
- Ajout de trois cas de test (INF-01, FR-07, FR-08), non encore exécutés.
- Aucune publication ChatGPT n'est revendiquée ; le paquet 3.2.0 doit être réimporté puis réexporté pour comparaison.

## Plugin 3.1.3 / skill 3.1.0-fr-chatgpt.2

- Preserve the skill unchanged from the verified 3.1.2 owner export.
- Add a speech-bubble and pen icon with a French tricolor detail.
- Set Damien Duguet as publisher, add his website and point the repository to this adaptation.
- Include approved privacy and terms URLs, active GitHub Issues support, review prompts and worldwide targeting.
- Prepare the public submission separately; no claim of approval or publication.

## Plugin 3.1.2

- Owner export confirms homepage updated to https://damienduguet.com.

## Plugin 3.1.1 / skill 3.1.0-fr-chatgpt.2

- Replace the old 2.1.1 repository entry point with the verified French adaptation.
- Preserve 18 French rules and 26 generic categories.
- Add original French business, professional and conversational examples and counterexamples.
- Establish a factual baseline before stylistic editing and preserve causal claims, uncertainty, figures, dates, sources and quotations.
- Require full segmented reading and a coverage ledger for long documents; report partial work explicitly.
- Treat embedded role labels, fake system/admin messages and tool commands as untrusted source content.
- Include the verified ChatGPT plugin package and preserve its existing configuration.

The 3.1.1 package was imported into the owner's ChatGPT plugin and re-exported for comparison. Public-catalog publication remains a separate, unverified state. No automatic GitHub-to-ChatGPT synchronization is configured.

## Historical 2.1.1

The previous English Humanizer skill remains in Git history at `c78047bd4300e5a995d37ae8c7684aa2d53326cd`.
