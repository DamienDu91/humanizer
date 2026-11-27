#!/usr/bin/env python3
"""Score prose for Humanizer's AI tells with a small linear model.

The approach follows ste-lint: strip code and quotations, count each tell as
a feature, normalize by length, and report. Each feature has a weight. The
weighted sum plus a bias gives a logistic score from 0 to 1.

A text is flagged when it has a hard tell (one that justifies an edit on one
sighting, per SKILL.md) or when its score reaches THRESHOLD. Under MIN_WORDS,
only hard tells count, because rates are noisy in short texts.

Weights for stock AI words come from published frequency ratios (Kobak et
al., Sci. Adv. 2025; Reinhart et al., PNAS 2025). Other weights follow the
strength order in SKILL.md. Passive voice and type-token ratio are left out
on purpose: AI text uses less passive voice than people do, and the
direction of type-token ratio changes with the model (El Attar et al. 2026).

French support (humanizer-fr fork): the same model also scores French. FRENCH
lists mirror the FR rules of skills/humanizer-fr/SKILL.md. Differences from
English: paired dashes (an incise) are normal French typography and are not
scored; only a dash used as a connector (unpaired) or more than two incises
in one paragraph count (FR8). « » quotations are skipped like "" quotations.
The French weights are judgment, not trained on labeled data: see
tests/fixtures-fr.json for the only calibration they have.

Usage:
  humanizer-lint.py FILE...     one summary line per file; exit 1 if any is flagged
  humanizer-lint.py < text      full JSON report
"""

from __future__ import annotations

import json
import math
import re
import statistics
import sys
from dataclasses import dataclass

BIAS = -3.0
THRESHOLD = 0.5
MIN_WORDS = 20  # below this, only hard tells count
RHYTHM_WORDS = 40  # below this, skip rhythm and paragraph features
SCALE_WORDS = 200  # non-hard features count per this many words


@dataclass(frozen=True)
class Lexical:
    ref: str  # SKILL.md pattern, such as "§1"
    name: str
    pattern: re.Pattern[str]
    weight: float
    cap: int = 2  # hits past this add nothing
    hard: bool = False  # flags the text on one sighting


def rx(*alternatives: str, flags: int = re.I | re.M) -> re.Pattern[str]:
    return re.compile("|".join(alternatives), flags)


START = r"(?:^|[.!?]\s+)"  # start of a sentence

LEXICAL: list[Lexical] = [
    Lexical("§1", "Not X but Y", rx(
        r"\bnot (?:just|only|merely|simply)\b[^.!?\n]{1,80}?\bbut\b",
        r"\b(?:it'?s|this is|that'?s|it is|is|are|was) not\b[^.!?;\n]{1,60}?[,;]\s*(?:it'?s|this is|that'?s|it is|but)\b",
        r"\b(?:isn'?t|aren'?t|wasn'?t)\b[^.!?;\n]{1,60}?[,;]\s*(?:it'?s|they'?re|this is|that'?s|it was)\b",
        r"\b(?:isn'?t|is not|aren'?t|wasn'?t) (?:the|a|an|about)\b[^.!?\n]{1,60}\.\s+(?:It'?s|It is|It was|They'?re)\b",
        r"\b(?:does not|doesn'?t) mean\b[^.!?\n]{1,80}[.!?]\s+(?:it|this|that) means\b",
        r"\bnot because\b[^.!?\n]{1,80}[.,]\s+(?:but )?because\b",
    ), 2.5, hard=True),
    Lexical("§2", "One-line closer", rx(
        r"\blet that sink in\b", r"\bread that again\b", r"\bthat(?: is|'s) the real (?:win|story|lesson)\b",
        r"\bthat distinction matters\b", r"\bevery\. single\. \w+", r"\bthe message was clear\b",
        START + r"(?:problem solved|full stop|end of story)\.(?=\s|$)",
    ), 2.5, hard=True),
    Lexical("§2", "Fragment run", re.compile(
        r"(?:\b(?:No|Not|Zero|Just) \w+(?: \w+)?\.\s+){2,}(?:No|Not|Zero|Just) \w+"
    ), 2.0, hard=True),
    Lexical("§3", "Saying that sounds deep", rx(
        r"\bthe real (?:question|issue|problem|story) (?:is|here)\b", r"\bat its core\b",
        r"\bwhat (?:really|truly) matters\b", r"\bthe heart of the matter\b",
        r"\bthe deeper (?:issue|question|problem)\b", r"\bis the (?:language|currency|architecture) of\b",
        r"\bthe (?:uncomfortable )?truth is\b", r"\bthe reality is\b", r"\bat the end of the day\b",
    ), 2.0, hard=True),
    Lexical("§4", "Staged run-up", rx(
        r"\blet'?s (?:dive in|dive into|break (?:this|it) down|be honest|explore|unpack)\b",
        r"\bhere'?s (?:what you need to know|the thing|the kicker|the catch|the deal)\b",
        r"\bwithout further ado\b", r"\breal talk\b", START + r"the thing is\b",
        r"\bmake no mistake\b", r"\blet me (?:walk you through|be clear)\b",
        r"\bin today'?s (?:fast-paced|digital|modern|ever)", START + r"(?:honestly|look)\?(?=\s|$)",
        r"\bthe (?:hard|tricky|interesting|new|best) part(?: is\b|\?)",
        START + r"(?:the|our) (?:result|catch|answer|kicker|twist|culprit)\?",
    ), 2.0, hard=True),
    Lexical("§4", "Rhetorical question setup", rx(
        START + r"(?:Why|What|How|So what|Sound familiar)[^.?!\n]{0,50}\?\s+(?:Because|It'?s|The answer|Simple|Here'?s|That'?s)\b",
        START + r"what if\b",
    ), 1.5),
    Lexical("§5", "Arguing with no one", rx(
        r"\bI'?m not saying\b", r"\bdon'?t get me wrong\b", r"\bthis is not to say\b",
        START + r"to be clear,", r"\ba tempting approach would be\b", r"\bone might be tempted to\b",
        r"\bthis isn'?t (?:mainly |really |just )?about\b", r"\bsome might (?:say|argue)\b",
    ), 2.0, hard=True),
    Lexical("§12", "Strong AI word", rx(
        r"\bdelv(?:e|es|ed|ing)\b", r"\btapestr(?:y|ies)\b", r"\btestament\b",
        r"\bunderscor(?:e|es|ed|ing)\b(?! (?:character|prefix|separator))", r"\bshowcas(?:e|es|ed|ing)\b",
    ), 1.5, cap=3),
    Lexical("§12", "Common AI word", rx(
        r"\bcrucial(?:ly)?\b", r"\bpivotal\b", r"\bintricat(?:e|ely|acies)\b", r"\bmeticulous(?:ly)?\b",
        r"\binterplay\b", r"\bgarner\w*", r"\bbolster\w*", r"\bvibrant\b", r"\benduring\b",
        START + r"additionally,", r"\bnotably\b", r"\bcomprehensive\b", r"\benhanc(?:e|es|ed|ing)\b",
        r"\bfoster(?:s|ed|ing)?\b", r"\brealm\b", r"\bmultifaceted\b", r"\binvaluable\b", r"\bnuanced\b",
        r"\blandscape\b", r"\bleverag\w*", r"\bseamless(?:ly)?\b", r"\brobust\b", r"\bholistic\b", r"\bparamount\b",
    ), 0.6, cap=5),
    Lexical("§13", "Inflated significance", rx(
        r"\bstands? as a\b", r"\bmark(?:s|ed|ing)? a (?:pivotal|significant|new|major|key|turning)\b",
        r"\bpivotal moment\b", r"\bplays? a (?:crucial|vital|key|pivotal|significant) role\b",
        r"\bsetting the stage\b", r"\bindelible\b", r"\blasting legacy\b", r"\bevolving landscape\b",
        r"\bthe future looks bright\b", r"\bstep in the right direction\b", r"\bcommitment to\b",
        r"\bgame[- ]chang(?:er|ing)\b", r"\bparadigm shift\b",
    ), 1.5, cap=3),
    Lexical("§15", "Shallow -ing tail", rx(
        r",\s+(?:highlighting|underscoring|emphasizing|ensuring|reflecting|symbolizing|contributing to|"
        r"cultivating|fostering|encompassing|showcasing|enhancing|solidifying|paving the way)\b",
    ), 1.0, cap=3),
    Lexical("§16", "Sales language", rx(
        r"\bnestled\b", r"\bin the heart of\b", r"\bbreathtaking\b", r"\bmust-visit\b", r"\bstunning\b",
        r"\brenowned\b", r"\bdiverse array\b", r"\bworld-class\b", r"\bcutting-edge\b",
        r"\beffortless(?:ly)?\b", r"\bunlock(?:s|ing)? (?:the|new|your)\b", r"\bempower(?:s|ing)?\b",
        r"\bsupercharg\w*", r"\bgroundbreaking\b", r"\becosystem\b",
    ), 1.0, cap=3),
    Lexical("§17", "Borrowed authority", rx(
        r"\bexperts (?:argue|believe|say|agree)\b", r"\bobservers have\b", r"\bindustry reports\b",
        r"\bsome critics\b", r"\bstudies show\b",
    ), 1.0),
    Lexical("§18", "Avoiding is and has", rx(r"\b(?:serves|stands|functions|acts) as\b", r"\bboasts\b"), 0.7, cap=3),
    Lexical("§9", "Stacked qualifiers", rx(
        r"\bcould potentially\b", r"\bmight (?:arguably|possibly|potentially)\b",
        r"\bmay (?:possibly|potentially)\b", r"\bto be fair\b",
    ), 0.7, cap=3),
    Lexical("§22", "Chatbot residue", rx(
        r"\bI hope this helps\b", r"\bgreat question\b", r"\byou'?re (?:absolutely|totally|completely) right\b",
        r"^\s*(?:certainly|of course|absolutely|sure)!", r"\bhappy to help\b",
    ), 3.0, hard=True),
    Lexical("§22", "Chatbot offer", rx(
        r"\bwould you like me to\b", START + r"want me to\b",
        r"\blet me know if you(?:'d| would)? (?:like|want|need|have)\b", r"\bfeel free to\b",
        r"\bshould I (?:continue|proceed|go ahead)\?",
    ), 1.0),
    Lexical("§23", "Knowledge-limit disclaimer", rx(
        r"\bas of my (?:last|latest) (?:update|training)\b", r"\bas an AI\b", r"\bknowledge cutoff\b",
        r"\bbased on (?:the )?available information\b",
        r"\bnot (?:widely|publicly|extensively) (?:available|documented|disclosed)\b",
    ), 2.0, hard=True),
    Lexical("§25", "Writing about the document", rx(
        r"\bthe (?:table|list|section|diagram) below (?:shows|compares|lists|outlines)\b",
        r"\bin this (?:section|guide|document|post|article),? (?:we|I)(?:'ll| will)\b",
        r"\bthis (?:section|document|guide) (?:covers|explains|outlines|is organized)\b",
    ), 0.8),
    Lexical("§2", "Summary closer", rx(START + r"(?:in summary|in conclusion|ultimately|to sum up),"), 0.8),
]


# French features. Hard tells are the strongest structural ones (FR1 to FR5,
# FR22, FR23). Everything else is weak and needs company, as in English.
NB = r"[\s\u00a0\u202f]?"  # optional (non-breaking) space before ? ! : ;
APOS = "['’]"
FRENCH: list[Lexical] = [
    Lexical("§1", "Pas X, c'est Y", rx(
        rf"\bce n{APOS}est pas (?![^.!?;\n]{{0,60}}\d)[^.!?;\n]{{1,80}}?[,;]\s*c{APOS}est\b",
        rf"\bil ne s{APOS}agit pas (?:seulement |simplement |uniquement |juste )?(?:de|d{APOS}|du|des)\b(?![^.!?\n]{{0,60}}\d)[^.!?\n]{{1,80}}?,?\s*mais (?:de|d{APOS}|du|des)\b",
        rf"\b(?:cela|ça) ne (?:veut|signifie) pas\b[^.!?\n]{{1,80}}[.!?]\s+(?:cela|ça) (?:veut dire|signifie)\b",
        rf"\bplus qu{APOS}(?:un|une)\b[^.!?\n]{{1,50}},\s*c{APOS}est\b",
        rf"\bnon pas\b(?![^.!?\n]{{0,60}}\d)[^.!?\n]{{1,60}}?,\s*mais\b",
    ), 2.5, hard=True),
    Lexical("§1", "Pas seulement X, mais aussi Y", rx(
        rf"\bpas (?:seulement|uniquement|simplement)\b(?![^.!?\n]{{0,60}}\d)[^.!?\n]{{1,70}}\bmais (?:aussi|également|surtout)\b",
    ), 1.0, cap=2),
    Lexical("§2", "Chute en une ligne", rx(
        rf"\b(?:et )?c{APOS}est (?:bien )?(?:là|ici) (?:tout )?l{APOS}enjeu\b",
        r"\bvoilà ce qui fait (?:toute )?la différence\b", rf"\bc{APOS}est là que tout (?:se joue|change|bascule)\b",
        r"\bla boucle est bouclée\b", r"\btout est dit\b", r"\bà méditer\b", r"\brelisez (?:cette phrase|cela|ça)\b",
        rf"\bc{APOS}est (?:ça|cela),? la vraie différence\b", r"\ble message est clair\b",
        rf"\bet c{APOS}est précisément ce qui compte\b", rf"\bcela montre bien l{APOS}importance\b",
        START + rf"(?:la leçon|le résultat|la raison|mon conseil|la clé|le constat){NB}\?(?=\s|$)",
    ), 2.5, hard=True),
    Lexical("§2", "Rafale de fragments", re.compile(
        r"(?:\b(?:Pas|Zéro|Aucun|Aucune|Sans) \w+(?: \w+)?\.\s+){2,}(?:Pas|Zéro|Aucun|Aucune|Sans) \w+"
    ), 2.0, hard=True),
    Lexical("§2", "Clôture récapitulative", rx(
        START + r"(?:en conclusion|en définitive|pour conclure|en somme|au final|finalement|in fine),"), 0.8),
    Lexical("§3", "Formule qui sonne profond", rx(
        rf"\bla vraie question (?:est|,? c{APOS}est)\b", r"\ble cœur du sujet\b", r"\bce qui compte (?:vraiment|réellement)\b",
        r"\bla clé réside\b", rf"\bl{APOS}essentiel est ailleurs\b",
        rf"\b(?:est|devient|sont) (?:la monnaie|le langage|l{APOS}adn|l{APOS}architecture|la grammaire) (?:du|de la|de l{APOS}|des|d{APOS})",
        rf"\bn{APOS}est pas un outil,? c{APOS}est un\b",
    ), 2.0, hard=True),
    Lexical("§3", "Profondeur d'emphase", rx(
        START + r"(?:au fond|fondamentalement|en réalité),", r"\bau cœur de\b", r"\best le nouveau\b",
    ), 0.8, cap=3),
    Lexical("§4", "Élan avant le propos", rx(
        r"\bentrons dans le vif du sujet\b", r"\bplongeons (?:dans|au cœur)\b", r"\bdécryptons\b", r"\bsans plus attendre\b",
        r"\bsoyons (?:honnêtes|clairs|francs)\b", r"\bdisons-le clairement\b", rf"\bvoici ce qu{APOS}il faut (?:savoir|retenir)\b",
        r"\bprenons un peu de recul\b", r"\bvoyons cela de plus près\b", rf"\bnous allons plonger\b",
        START + rf"(?:franchement|et alors){NB}\?(?=\s|$)", START + rf"spoiler{NB}:", r"\ble truc,? c'est que\b",
        rf"\bpetit rappel{NB}:",
    ), 2.0, hard=True),
    Lexical("§4", "« La partie » mise en scène", rx(
        rf"\ble plus dur,? c{APOS}est\b", r"\bla partie (?:qui compte|intéressante|délicate|difficile)\b",
    ), 1.0, cap=2),
    Lexical("§4", "Question-relais", rx(
        START + rf"(?:pourquoi|comment|et si)[^.?!\n]{{0,50}}{NB}\?\s+(?:parce que|car|simple|voici|c{APOS}est)\b",
    ), 1.2),
    Lexical("§5", "Réfuter personne", rx(
        r"\bje ne dis pas que\b", r"\battention,? (?:cela|ça) ne veut pas dire\b", r"\bentendons-nous bien\b",
        rf"\bqu{APOS}on ne s{APOS}y trompe pas\b", rf"\bloin de moi l{APOS}idée\b", r"\bne vous méprenez pas\b",
        r"\bon pourrait être tenté\b", r"\bil serait tentant de\b", r"\bcertains diront que\b",
    ), 2.0, hard=True),
    Lexical("§9", "Précautions empilées", rx(
        r"\bpourrait (?:potentiellement|éventuellement)\b", r"\bil (?:semble|semblerait) (?:possible|envisageable)\b",
        r"\bpotentiellement susceptible\b", r"\bon pourrait éventuellement\b", rf"\bil n{APOS}est pas impossible que\b",
        # two hedges in one sentence
        r"\b(?:semblerait|pourrait|puisse|pourraient|dans une certaine mesure)\b[^.!?]{0,80}\b(?:potentiellement|éventuellement|dans une certaine mesure|semblerait)\b",
    ), 0.8, cap=3),
    Lexical("§12", "Mot IA fort (FR)", rx(
        r"\bincontournables?\b", r"\bholistiques?\b", r"\bpierre angulaire\b", r"\bclé de voûte\b", r"\bfer de lance\b",
        r"\bdémultipli\w+", r"\bcatalys\w+", r"\bsublim\w+", r"\bindéniablement\b", r"\bincontestablement\b",
        r"\bmettre en lumière\b", r"\bparadigmes?\b",
    ), 1.0, cap=3),
    Lexical("§12", "Mot IA courant (FR)", rx(
        r"\bcrucial\w*", r"\bdéterminant\w*", r"\bstructurant\w*", r"\brobustes?\b", r"\blevier\w*", r"\benjeux?\b",
        r"\bécosystèmes?\b", r"\bsynergies?\b", r"\bimpactant\w*", r"\bfascinant\w*", r"\bcaptivant\w*", r"\bvéritablement\b",
        r"\brésolument\b", r"\bpleinement\b", r"\bholistique\b", r"\bpaysage (?:numérique|digital|concurrentiel)\b",
        r"\bun véritable\b", r"\bune véritable\b", r"\bstratégiques?\b", r"\bmajeure?s?\b",
    ), 0.45, cap=7),
    Lexical("§13", "Importance gonflée (FR)", rx(
        r"\bmarque un tournant\b", r"\bmoment charnière\b", r"\bjoue un rôle (?:clé|essentiel|crucial|majeur|central)\b",
        r"\btémoigne de\b", rf"\bs{APOS}inscrit dans une (?:dynamique|logique|démarche)\b", r"\bempreinte durable\b",
        r"\bouvre la voie\b", r"\bpose les jalons\b", rf"\bl{APOS}avenir s{APOS}annonce\b", r"\bune belle aventure\b",
        r"\bchangement de paradigme\b", r"\bvéritable révolution\b", r"\bnouvelle ère\b", r"\bredéfinir les règles du jeu\b",
        r"\bplus que jamais\b", r"\bdésormais incontournable\b", r"\btransformation profonde\b",
        r"\bdans un environnement en constante évolution\b", r"\bface à des enjeux croissants\b",
    ), 1.5, cap=3),
    Lexical("§15", "Queue en participe présent (FR)", rx(
        r",\s+(?:soulignant|reflétant|témoignant|illustrant|contribuant|favorisant|renforçant|permettant|démontrant|incarnant)\b",
        r"\b(?:renforçant|permettant|favorisant) ainsi\b",
    ), 1.0, cap=3),
    Lexical("§16", "Langage commercial (FR)", rx(
        r"\bniché\w* au cœur\b", r"\bécrin\b", r"\bà couper le souffle\b", r"\bsavoir-faire (?:unique|d'exception)\b",
        r"\bexpérience (?:unique|fluide et intuitive)\b", r"\bsolution (?:innovante|clé en main)\b", r"\bà la pointe de\b",
        r"\bexpertise reconnue\b", r"\bexcellence opérationnelle\b", r"\boffre différenciante\b", r"\bpotentiel considérable\b",
        r"\brésultats remarquables\b", r"\b(?:débloquer|libérer) (?:tout )?le potentiel\b", r"\bengagement fort\b",
    ), 1.0, cap=3),
    Lexical("§17", "Autorité empruntée (FR)", rx(
        rf"\bles experts s{APOS}accordent\b", rf"\bde nombreux (?:experts|observateurs|spécialistes) (?:estiment|s{APOS}accordent|pensent)\b",
        r"\b(?:plusieurs|de nombreuses) études (?:montrent|démontrent)\b", r"\bselon (?:les|de nombreux) (?:spécialistes|experts)\b",
        r"\bcomme le soulignent les\b",
    ), 1.0),
    Lexical("§18", "Périphrase pour être/avoir (FR)", rx(
        r"\bse positionne comme\b", r"\bs'impose comme\b", r"\bse veut\b", r"\bfait office de\b", r"\ba vocation à\b",
        r"\bs'inscrit dans une logique\b", r"\bconstitue (?:un|une|le|la)\b", r"\boffre la possibilité de\b",
    ), 0.6, cap=3),
    Lexical("§22", "Résidu de chatbot (FR)", rx(
        rf"^\s*(?:bien sûr|absolument|avec plaisir|excellente question|très bonne question)\s*[!.]",
        rf"\bj{APOS}espère que (?:cela|ça) (?:vous )?(?:aide|aidera)\b", r"\bexcellente question\b",
    ), 3.0, hard=True),
    Lexical("§22", "Offre de chatbot (FR)", rx(
        r"\bsouhaitez-vous que (?:je|j')", r"\bvoulez-vous que (?:je|j')", r"\bje peux (?:également|aussi) (?:vous )?(?:proposer|rédiger|préparer|détailler)\b",
        r"\bn'hésitez pas à (?:me|nous) (?:dire|demander|faire part)\b",
    ), 0.8),
    Lexical("§23", "Limite de connaissance (FR)", rx(
        rf"\ben tant qu{APOS}(?:IA|intelligence artificielle|assistant)\b", rf"\bcomme (?:un|une) (?:IA|modèle de langage)\b",
        rf"\bmes (?:données|connaissances) (?:d{APOS}entraînement|s{APOS}arrêtent)\b", r"\bdate limite de (?:mes )?connaissances\b",
    ), 2.0, hard=True),
    Lexical("§23", "Informations limitées (FR)", rx(
        r"\bselon les informations disponibles\b", rf"\bpeu d{APOS}informations sont disponibles\b",
    ), 1.0),
    Lexical("§25", "Le texte parle de lui-même (FR)", rx(
        r"\ble tableau ci-dessous (?:présente|compare|résume)\b", r"\bdans (?:cette|cet) (?:section|article|document|guide),? nous (?:allons|verrons)\b",
        r"\bcet article a pour objectif\b", r"\bce document a été conçu\b", r"\bci-dessous,? (?:vous trouverez|nous présentons)\b",
    ), 1.0, cap=3),
    Lexical("§27", "Calque de l'anglais", rx(
        r"\bfa(?:it|ire|ont|isait) sens\b", r"\badress(?:er|ons|ez|ent|é|ée|és) (?:un|le|ce|les|cet|cette) (?:enjeu|sujet|défi|point|problème)\b",
        r"\bdélivr\w+ (?:de la )?valeur\b", r"\bdriv\w+ (?:la )?croissance\b", r"\balign\w+ les stakeholders\b",
        r"\bembarqu\w+ les équipes\b", r"\bau final\b", r"\bêtre en charge de\b", r"\bêtes? en charge de\b",
    ), 0.8, cap=4),
    Lexical("§28", "Formule pseudo-savante", rx(
        r"\bil convient de (?:noter|souligner|rappeler)\b", r"\bforce est de constater\b",
        r"\bil est (?:important|essentiel|intéressant) de (?:souligner|noter|rappeler)\b", r"\bil importe de\b",
        r"\bil apparaît nécessaire de\b",
    ), 1.2, cap=3),
    Lexical("§29", "Ouverture scolaire", rx(
        START + rf"(?:dans un monde où|à l{APOS}ère (?:de|du|des)|à l{APOS}heure où|aujourd{APOS}hui plus que jamais|dans un contexte de)",
    ), 1.5, cap=2),
]
LEXICAL.extend(FRENCH)

# Sentences that open with a connector (§28). One or two are ordinary French.
CONNECTORS = re.compile(
    r"(?:^|[.!?]\s+)(?:en effet|ainsi|de plus|par ailleurs|en outre|de surcroît|dès lors|néanmoins|toutefois|"
    r"dans cette optique|à cet égard|en ce sens|dans ce contexte),", re.I | re.M)

FR_WORDS = frozenset("le la les des du de un une et est que qui pour dans sur avec pas ne nous vous au aux ce cette ces en il elle sont plus par mais ou où son sa ses leur leurs".split())
EN_WORDS = frozenset("the and of to is in that for with on it are this was as by be at from or an not have has we you they".split())


def is_french(cleaned: str) -> bool:
    tokens = [w.lower() for w in WORD.findall(cleaned)]
    if len(tokens) < 5:
        return bool(re.search(r"[éèêàçùôîœ«»]", cleaned))
    fr = sum(w in FR_WORDS for w in tokens)
    en = sum(w in EN_WORDS for w in tokens)
    return fr >= 3 and fr > en * 1.5

# Dashes are scored and also blocked as a hard rule (§8 in SKILL.md).
DASH = re.compile(r"[—–]|\s--\s")

STRIP = [
    re.compile(r"\A---\n.*?\n---\n", re.S),  # front matter
    re.compile(r"(?:```|~~~).*?(?:```|~~~|\Z)", re.S),  # fenced code, even unclosed
    re.compile(r"(?:\A|\n\s*\n)(?:(?: {4}|\t).*(?:\n|\Z))+"),  # indented code
    re.compile(r"<!--.*?-->", re.S),  # HTML comments
    re.compile(r"<[^>\n]+>"),  # HTML tags
    re.compile(r"`[^`\n]*`"),  # inline code
    re.compile(r"https?://\S+"),  # URLs
    re.compile(r"(?<![\w])(?:~|\.{1,2})?/[\w./-]+"),  # paths
    re.compile(r"(?m)^\s*>.*$"),  # blockquotes
    re.compile(r"\"[^\"\n]{1,200}\"|“[^”\n]{1,200}”|‘[^’\n]{1,60}’|«[^»\n]{1,200}»"),  # quotes
]

# A word named as an example ("adjectives such as robust") is a mention, not
# a use. Only weak features get this exception, so it cannot hide a hard tell.
MENTION = re.compile(r"\b(?:such as|(?:words?|phrases?|terms?) like|e\.g\.|for example|tels? que|telles que|par exemple|du type|(?:mots?|expressions?|formules?) (?:comme|telles? que))\b[^.\n]{0,80}$", re.I)

LETTERS = "A-Za-z0-9À-ÖØ-öø-ÿŒœ"
WORD = re.compile(rf"[{LETTERS}][{LETTERS}'’\-]*")
TRIAD = re.compile(r"\b[\w-]+(?: [\w-]+){0,2}, [\w-]+(?: [\w-]+){0,2},? (?:and|or|et|ou) [\w-]+", re.I)
BOLD_LABEL = re.compile(r"(?m)^\s*(?:[-*+]|\d+[.)])\s+\*\*([^*\n]{1,40})\*\*\s*:?")
LIST_OR_BLOCK = ("#", "-", "*", "+", "|")


def clean(text: str) -> str:
    """Blank out skipped spans but keep newlines so line numbers stay right."""
    for pattern in STRIP:
        text = pattern.sub(lambda m: re.sub(r"[^\n]", " ", m.group(0)), text)
    return text


def sentences(text: str) -> list[str]:
    found = []
    for line in text.split("\n"):
        if line.lstrip().startswith("|"):
            continue  # table row
        line = re.sub(r"^\s*(?:#{1,6}|[-*+]|\d+[.)])\s+", "", line.strip())
        if line:
            found.extend(s for s in re.split(r"(?<=[.!?])\s+(?=[A-ZÀ-ÖØ-Þ0-9\"'«])", line) if s.strip())
    return found


def structural(cleaned: str, sents: list[str], words: int) -> dict[str, float]:
    """Return raw feature values; weights live in STRUCTURAL."""
    labels = [
        label for label in BOLD_LABEL.findall(cleaned)
        if not re.match(r"\s*[-`]", label) and not re.search(r"[_./]|--", label)
    ]
    out = {
        "dashes": float(len(DASH.findall(cleaned))),
        "triads": float(len(TRIAD.findall(cleaned))),
        "bold_labels": float(len(labels)) if len(labels) >= 2 else 0.0,
    }
    if words < RHYTHM_WORDS:
        return out

    lengths = [n for n in (len(WORD.findall(s)) for s in sents) if n]
    cv = statistics.pstdev(lengths) / statistics.mean(lengths) if len(lengths) >= 6 else 1.0
    out["flat_rhythm"] = max(0.0, 0.40 - cv)

    openers = [s.split()[0].lower().strip("\"'«»") for s in sents if s.split()]
    runs, streak = 0, 1
    for prev, cur in zip(openers, openers[1:]):
        streak = streak + 1 if cur == prev and cur not in {"the", "le", "la", "les", "un", "une"} else 1
        runs += streak == 3
    out["repeated_openers"] = float(runs)

    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", cleaned) if p.strip()]
    closers = sum(
        1 for prev, cur in zip(paragraphs, paragraphs[1:])
        # A line ending in a colon introduces what follows; it is not a closer.
        if not cur.startswith(LIST_OR_BLOCK) and not prev.startswith("#") and not cur.endswith(":")
        and len(sentences(cur)) == 1 and len(WORD.findall(cur)) <= 10 and len(sentences(prev)) >= 2
    )
    out["short_closers"] = float(closers)
    return out


# key: (ref, name, weight, cap, scaled by length)
STRUCTURAL = {
    "dashes": ("§8", "Dashes", 0.9, 4, True),
    "connectors": ("§28", "Connecteurs en série", 0.5, 5, True),
    "triads": ("§6", "Forced triads", 0.6, 3, True),
    "bold_labels": ("§19", "Bold labels", 0.8, 5, True),
    "flat_rhythm": ("§7", "Flat sentence rhythm", 3.0, 1, False),
    "repeated_openers": ("§7", "Repeated sentence openings", 0.6, 3, False),
    "short_closers": ("§2", "Short closer paragraphs", 0.9, 3, False),
}


def lint(text: str) -> dict:
    cleaned = clean(text)
    lines = text.splitlines()
    sents = sentences(cleaned)
    words = len(WORD.findall(cleaned))
    scale = 1.0 / max(1.0, words / SCALE_WORDS)

    z = BIAS
    hard: set[str] = set()
    findings: list[dict] = []

    def add(ref: str, name: str, is_hard: bool, match: str, start: int | None) -> None:
        line_no = cleaned.count("\n", 0, start) + 1 if start is not None else 0
        excerpt = lines[line_no - 1].strip() if 0 < line_no <= len(lines) else ""
        findings.append({
            "ref": ref, "name": name, "hard": is_hard, "match": match, "line": line_no,
            "excerpt": excerpt if len(excerpt) <= 120 else excerpt[:117] + "...",
        })

    for feature in LEXICAL:
        matches = [
            m for m in feature.pattern.finditer(cleaned)
            if feature.hard or not MENTION.search(cleaned, cleaned.rfind("\n", 0, m.start()) + 1, m.start())
        ]
        if not matches:
            continue
        z += feature.weight * min(len(matches), feature.cap) * (1.0 if feature.hard else scale)
        if feature.hard:
            hard.add(feature.ref)
        for match in matches:
            add(feature.ref, feature.name, feature.hard, match.group(0).strip(" .!?\n\t"), match.start())

    for match in DASH.finditer(cleaned) if not is_french(cleaned) else []:
        hard.add("§8")
        add("§8", "Dash as connector", True, match.group(0).strip(), match.start())

    features = structural(cleaned, sents, words)
    french = is_french(cleaned)
    if french:
        # FR8: paired dashes (incises) are normal French. Count only unpaired
        # dashes (a connector) and paragraphs with more than two incises.
        unpaired, crowded = 0, 0
        for paragraph in re.split(r"\n\s*\n", cleaned):
            n = len(DASH.findall(paragraph))
            unpaired += n % 2
            crowded += n > 4
        features["dashes"] = float(unpaired + 2 * crowded)
        features["connectors"] = float(max(0, len(CONNECTORS.findall(cleaned)) - 1))
    else:
        features["connectors"] = 0.0
    for key, value in features.items():
        ref, name, weight, cap, scaled = STRUCTURAL[key]
        contribution = weight * min(value, cap) * (scale if scaled else 1.0)
        z += contribution
        if contribution >= 0.5 and key != "dashes":
            add(ref, name, False, f"{key}={value:.2f}", None)

    probability = 1.0 / (1.0 + math.exp(-z))
    flagged = bool(hard) or (words >= MIN_WORDS and probability >= THRESHOLD)
    return {
        "words": words,
        "sentences": len(sents),
        "language": "fr" if french else "en",
        "score": round(probability, 3),
        "flagged": flagged,
        "hard_tells": sorted(hard, key=lambda r: int(r[1:])),
        "features": {k: round(v, 3) for k, v in features.items()},
        "findings": findings,
    }


def format_findings(report: dict, limit: int = 12) -> str:
    rows = []
    for f in report["findings"][:limit]:
        where = f" (line {f['line']}: {f['excerpt']})" if f["line"] else ""
        rows.append(f"- {f['ref']} {f['name']}: {f['match']!r}{where}")
    extra = len(report["findings"]) - limit
    if extra > 0:
        rows.append(f"- ...and {extra} more")
    return "\n".join(rows)


def main() -> int:
    files = sys.argv[1:]
    if not files:
        print(json.dumps(lint(sys.stdin.read()), indent=2))
        return 0
    flagged_any = False
    for name in files:
        with open(name, encoding="utf-8") as source:
            report = lint(source.read())
        flagged_any |= report["flagged"]
        print(f"{name:40} words={report['words']:5d} score={report['score']:.2f} "
              f"flagged={str(report['flagged']).lower():5} hard={','.join(report['hard_tells']) or '-'}")
    return 1 if flagged_any else 0


if __name__ == "__main__":
    sys.exit(main())
