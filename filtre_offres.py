#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Filtre un CSV d'offres d'emploi sur une liste de mots-clés
et génère une synthèse Markdown triée par date.

Usage :
    python filtre_offres.py offres.csv
    python filtre_offres.py offres.csv -o synthese.md -m python -m "data engineer"
"""

import argparse
import csv
import re
import sys
import unicodedata
from datetime import date, datetime, timedelta
from pathlib import Path

# ---------------------------------------------------------------------------
# CONFIGURATION — modifiez cette liste avec vos propres mots-clés.
# La recherche ignore la casse et les accents.
# ---------------------------------------------------------------------------
# Chaque mot-clé est cherché comme sous-chaîne, sans casse ni accents : le
# radical le plus court attrape donc toutes les formes dérivées. Le commentaire
# à droite rappelle ce que chaque entrée couvre.
#
# Exception : un mot-clé écrit TOUT EN MAJUSCULES est traité comme un acronyme
# et cherché comme mot entier. Indispensable pour « IT » — en sous-chaîne, les
# lettres « it » se trouvent dans « sécurité », « qualité », « activité »...
# et retiendraient à peu près n'importe quelle offre.
MOTS_CLES = [
    "alternance",
    "alternant",        # alternant, alternante
    "apprenti",         # apprenti, apprentie, apprentissage
    "technicien",       # technicien, technicienne
    "informatique",
    "réseau",           # réseau, réseaux, réseautage
    "système",          # système, systèmes
    "cyber",            # cyber, cybersécurité, cyberdéfense
    "sécurité",         # sécurité, sécurités, cybersécurité
    "support",
    "administrateur",   # administrateur, administrateurs
    "infra",            # infra, infrastructure, infrastructures
    "IT",               # acronyme : mot entier uniquement
]

# Colonnes attendues dans le CSV (en-tête obligatoire, ordre libre).
COLONNES_ATTENDUES = ["titre", "entreprise", "ville", "lien", "date"]

# Colonnes fouillées par la recherche de mots-clés.
COLONNES_RECHERCHE = ["titre", "entreprise", "ville"]

# Formats de date acceptés, essayés dans cet ordre.
FORMATS_DATE = [
    "%Y-%m-%d",
    "%d/%m/%Y",
    "%d-%m-%Y",
    "%Y/%m/%d",
    "%d.%m.%Y",
    "%Y-%m-%dT%H:%M:%S",
]

# Délimiteurs testés par la détection automatique.
DELIMITEURS = [",", ";", "\t", "|"]

# --- Dates relatives (Indeed, HelloWork) -----------------------------------
# Ces sites n'affichent pas de date absolue mais « il y a 3 jours ». On les
# convertit par rapport à la date du jour. Mois et années sont approximés
# (30 et 365 jours) : suffisant pour trier, mais ce n'est pas la date de
# publication exacte.
JOURS_PAR_UNITE = {
    "minute": 0,
    "heure": 0,
    "jour": 1,
    "semaine": 7,
    "mois": 30,
    "an": 365,
    "annee": 365,
}

NOMBRES_EN_MOTS = {
    "un": 1, "une": 1, "deux": 2, "trois": 3, "quatre": 4, "cinq": 5,
    "six": 6, "sept": 7, "huit": 8, "neuf": 9, "dix": 10, "quinze": 15,
    "trente": 30,
}

# « [publiée] il y a [plus de] 3 jours », « 30+ jours », « il y a une semaine »
MOTIF_RELATIF = re.compile(
    r"(?:il\s+y\s+a\s+)?"
    r"(?:plus\s+de\s+|environ\s+|pres\s+de\s+)?"
    r"(\d+|une?|deux|trois|quatre|cinq|six|sept|huit|neuf|dix|quinze|trente)"
    r"\s*\+?\s*"
    r"(minutes?|heures?|jours?|semaines?|mois|annees?|ans?)"
    r"(?![a-z])"
)


class ErreurCSV(Exception):
    """Le CSV est inutilisable : fichier absent, vide ou en-tête invalide."""


def securiser_console():
    """
    Évite un plantage à l'affichage sur les consoles Windows anciennes.

    Une console en cp437/cp850 ne sait pas encoder « — » ou « » » : sans cela,
    print() lève UnicodeEncodeError et le script échoue alors que le rapport
    a déjà été écrit correctement. Le fichier Markdown reste en UTF-8 pur.
    """
    for flux in (sys.stdout, sys.stderr):
        try:
            flux.reconfigure(errors="replace")
        except (AttributeError, ValueError, OSError):
            pass  # flux redirigé ou non reconfigurable : on continue


# ---------------------------------------------------------------------------
# Normalisation / utilitaires
# ---------------------------------------------------------------------------

def normaliser(texte):
    """Minuscules sans accents, pour comparer mots-clés et contenu."""
    if not texte:
        return ""
    decompose = unicodedata.normalize("NFD", str(texte))
    sans_accents = "".join(c for c in decompose if unicodedata.category(c) != "Mn")
    return sans_accents.casefold().strip()


def echapper_markdown(texte):
    """Neutralise les caractères Markdown qui casseraient le tableau."""
    if texte is None:
        return ""
    texte = str(texte).replace("\r", " ").replace("\n", " ").strip()
    texte = texte.replace("|", "\\|")
    return re.sub(r"([\[\]*_`])", r"\\\1", texte)


def lien_valide(lien):
    """N'accepte que http(s) — évite les liens javascript: dans le Markdown."""
    return bool(lien) and re.match(r"^https?://\S+$", lien.strip(), re.IGNORECASE)


def parser_date(valeur):
    """Retourne un objet date, ou None si la valeur est illisible."""
    if not valeur:
        return None
    brut = str(valeur).strip()
    for fmt in FORMATS_DATE:
        try:
            return datetime.strptime(brut, fmt).date()
        except ValueError:
            continue
    return None


def parser_date_relative(valeur, aujourdhui=None):
    """
    Convertit une mention relative française en date absolue.

    Reconnaît « publiée à l'instant », « aujourd'hui », « hier »,
    « avant-hier », « il y a 3 jours », « il y a 2 semaines »,
    « il y a plus de 30 jours », « il y a un mois »...

    Retourne None si rien n'est reconnu : l'appelant garde alors sa tolérance
    habituelle (offre conservée, classée en fin de liste).
    """
    if aujourdhui is None:
        aujourdhui = date.today()

    # L'apostrophe typographique survit à la normalisation : on l'uniformise.
    texte = normaliser(valeur).replace("’", "'")
    if not texte:
        return None

    if "instant" in texte or "maintenant" in texte:
        return aujourdhui
    if "avant-hier" in texte or "avant hier" in texte:
        return aujourdhui - timedelta(days=2)
    if "hier" in texte:
        return aujourdhui - timedelta(days=1)
    if "aujourd'hui" in texte or "aujourdhui" in texte:
        return aujourdhui

    trouve = MOTIF_RELATIF.search(texte)
    if not trouve:
        return None

    quantite, unite = trouve.group(1), trouve.group(2)
    nombre = NOMBRES_EN_MOTS.get(quantite)
    if nombre is None:
        try:
            nombre = int(quantite)
        except ValueError:
            return None

    if unite != "mois":                 # « mois » est invariable
        unite = unite.rstrip("s")
    jours = JOURS_PAR_UNITE.get(unite)
    if jours is None:
        return None

    try:
        return aujourdhui - timedelta(days=jours * nombre)
    except (OverflowError, OSError):    # quantité absurde : on reste tolérant
        return None


# ---------------------------------------------------------------------------
# Lecture du CSV
# ---------------------------------------------------------------------------

def detecter_delimiteur(echantillon):
    """Sniff du délimiteur, avec repli sur le caractère le plus fréquent."""
    try:
        return csv.Sniffer().sniff(echantillon, delimiters="".join(DELIMITEURS)).delimiter
    except csv.Error:
        premiere_ligne = echantillon.splitlines()[0] if echantillon.splitlines() else ""
        comptes = {d: premiere_ligne.count(d) for d in DELIMITEURS}
        meilleur = max(comptes, key=comptes.get)
        return meilleur if comptes[meilleur] > 0 else ","


def lire_offres(chemin):
    """
    Lit le CSV et retourne (offres, anomalies).

    offres    : liste de dicts {titre, entreprise, ville, lien, date, date_obj}
    anomalies : liste de messages sur les lignes ignorées ou incomplètes

    Lève ErreurCSV si le fichier entier est inexploitable.
    """
    chemin = Path(chemin)
    if not chemin.exists():
        raise ErreurCSV("fichier introuvable : {}".format(chemin))
    if not chemin.is_file():
        raise ErreurCSV("ce n'est pas un fichier : {}".format(chemin))

    # utf-8-sig retire le BOM d'Excel ; repli latin-1 pour les exports anciens.
    contenu = None
    for encodage in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            contenu = chemin.read_text(encoding=encodage)
            break
        except UnicodeDecodeError:
            continue
    if contenu is None:
        raise ErreurCSV("encodage illisible (ni UTF-8, ni CP1252, ni Latin-1)")

    if not contenu.strip():
        raise ErreurCSV("fichier vide")

    delimiteur = detecter_delimiteur(contenu[:4096])
    lecteur = csv.DictReader(contenu.splitlines(), delimiter=delimiteur)

    if not lecteur.fieldnames:
        raise ErreurCSV("aucune ligne d'en-tête détectée")

    # Correspondance souple des en-têtes : casse, accents et espaces ignorés.
    entetes = {normaliser(nom): nom for nom in lecteur.fieldnames if nom}
    manquantes = [c for c in COLONNES_ATTENDUES if normaliser(c) not in entetes]
    if manquantes:
        raise ErreurCSV(
            "colonnes manquantes : {} - attendu : {} (trouve : {})".format(
                ", ".join(manquantes),
                ", ".join(COLONNES_ATTENDUES),
                ", ".join(lecteur.fieldnames),
            )
        )

    offres = []
    anomalies = []

    for numero, ligne in enumerate(lecteur, start=2):  # ligne 1 = en-tête
        try:
            # Colonnes surnuméraires : csv les range sous la clé None.
            if ligne.get(None):
                anomalies.append(
                    "ligne {} : {} champ(s) en trop, ignoré(s)".format(
                        numero, len(ligne[None])
                    )
                )

            offre = {c: (ligne.get(entetes[normaliser(c)]) or "").strip()
                     for c in COLONNES_ATTENDUES}

            if not any(offre.values()):
                continue  # ligne vide, sans intérêt à signaler

            if not offre["titre"]:
                anomalies.append("ligne {} : titre absent, offre ignorée".format(numero))
                continue

            offre["date_obj"] = parser_date(offre["date"])
            offre["date_relative"] = False
            if offre["date_obj"] is None and offre["date"]:
                # Deuxième essai : mention relative copiée depuis Indeed
                # ou HelloWork (« il y a 3 jours »).
                calculee = parser_date_relative(offre["date"])
                if calculee is not None:
                    offre["date_obj"] = calculee
                    offre["date_relative"] = True

            if offre["date"] and offre["date_obj"] is None:
                anomalies.append(
                    "ligne {} : date illisible « {} », offre classée en fin de liste".format(
                        numero, offre["date"]
                    )
                )
            elif not offre["date"]:
                anomalies.append(
                    "ligne {} : date absente, offre classée en fin de liste".format(numero)
                )

            if offre["lien"] and not lien_valide(offre["lien"]):
                anomalies.append(
                    "ligne {} : lien non http(s) ignoré « {} »".format(
                        numero, offre["lien"][:60]
                    )
                )
                offre["lien"] = ""

            offres.append(offre)

        except (csv.Error, AttributeError, TypeError) as exc:
            anomalies.append("ligne {} : illisible ({}), ignorée".format(numero, exc))

    return offres, anomalies


# ---------------------------------------------------------------------------
# Filtrage
# ---------------------------------------------------------------------------

def construire_test(mot):
    """
    Retourne une fonction qui teste la présence d'un mot-clé dans un texte
    déjà normalisé, ou None si le mot-clé est vide.

    Un acronyme (tout en majuscules) ou un mot-clé de 2 caractères ou moins
    est cherché comme mot entier : « IT » ne doit pas se déclencher sur les
    lettres « it » au milieu de « sécurité ». Les autres restent cherchés en
    sous-chaîne, ce qui attrape pluriels et mots composés.
    """
    norme = normaliser(mot)
    if not norme:
        return None

    mot_entier = len(norme) <= 2 or (mot.isupper() and any(c.isalpha() for c in mot))
    if mot_entier:
        motif = re.compile(r"\b{}\b".format(re.escape(norme)))
        return lambda cible: motif.search(cible) is not None
    return lambda cible: norme in cible


def filtrer(offres, mots_cles):
    """
    Garde les offres dont un champ de recherche contient un mot-clé.
    Ajoute la clé 'correspondances' (liste des mots-clés trouvés).
    """
    tests = [(mot, construire_test(mot)) for mot in mots_cles]
    tests = [(mot, test) for mot, test in tests if test is not None]
    if not tests:
        raise ValueError("aucun mot-clé exploitable")

    retenues = []
    for offre in offres:
        cible = " ".join(normaliser(offre.get(c, "")) for c in COLONNES_RECHERCHE)
        trouves = [mot for mot, test in tests if test(cible)]
        if trouves:
            offre["correspondances"] = trouves
            retenues.append(offre)
    return retenues


def _cle_date(valeur, recent_dabord):
    """Ordinal de date, inversé si l'on veut le plus récent en premier."""
    if valeur is None:
        return 0
    return -valeur.toordinal() if recent_dabord else valeur.toordinal()


def trier(offres, recent_dabord=True):
    """Tri par date. Les dates absentes ou illisibles finissent toujours en queue."""
    return sorted(
        offres,
        key=lambda o: (
            o["date_obj"] is None,                       # None toujours en dernier
            _cle_date(o["date_obj"], recent_dabord),
            normaliser(o["titre"]),                      # départage à date égale
        ),
    )


# ---------------------------------------------------------------------------
# Génération du Markdown
# ---------------------------------------------------------------------------

def generer_markdown(offres, mots_cles, total_lu, anomalies, source, recent_dabord=True):
    """Construit le rapport Markdown complet sous forme de chaîne."""
    lignes = []
    aj = lignes.append

    aj("# Synthèse des offres d'emploi")
    aj("")
    aj("- **Source** : `{}`".format(source))
    aj("- **Généré le** : {}".format(datetime.now().strftime("%d/%m/%Y à %H:%M")))
    aj("- **Mots-clés** : {}".format(", ".join("`{}`".format(m) for m in mots_cles)))
    aj("- **Offres retenues** : {} sur {} lues".format(len(offres), total_lu))
    aj("- **Tri** : date {}".format("décroissante" if recent_dabord else "croissante"))
    relatives = sum(1 for o in offres if o.get("date_relative"))
    if relatives:
        aj("- **Dates relatives converties** : {}".format(relatives))
    aj("")

    if not offres:
        aj("> Aucune offre ne correspond aux mots-clés.")
        aj("")
    else:
        aj("## Offres")
        aj("")
        aj("| Date | Titre | Entreprise | Ville | Mots-clés |")
        aj("|------|-------|------------|-------|-----------|")
        for offre in offres:
            titre = echapper_markdown(offre["titre"])
            cellule_titre = (
                "[{}]({})".format(titre, offre["lien"]) if offre["lien"] else titre
            )
            # Colonne Date homogène : soit une date ISO, soit _n/a_. La valeur
            # brute illisible n'est pas affichée ici — la section Anomalies la
            # rapporte déjà avec son numéro de ligne.
            if offre["date_obj"]:
                cellule_date = offre["date_obj"].strftime("%Y-%m-%d")
                if offre.get("date_relative"):
                    cellule_date += " \\*"      # calculée, voir légende
            else:
                cellule_date = "_n/a_"

            aj("| {} | {} | {} | {} | {} |".format(
                cellule_date,
                cellule_titre,
                echapper_markdown(offre["entreprise"]) or "_n/a_",
                echapper_markdown(offre["ville"]) or "_n/a_",
                ", ".join(echapper_markdown(m) for m in offre["correspondances"]),
            ))
        aj("")

        if relatives:
            aj("\\* Date calculée à partir d'une mention relative "
               "(« il y a 3 jours »), donc approximative.")
            aj("")

        # Répartition par mot-clé : utile pour ajuster la liste.
        aj("## Répartition par mot-clé")
        aj("")
        for mot in mots_cles:
            nb = sum(1 for o in offres if mot in o["correspondances"])
            aj("- `{}` : {} offre(s)".format(mot, nb))
        aj("")

    if anomalies:
        aj("## Anomalies détectées ({})".format(len(anomalies)))
        aj("")
        for message in anomalies:
            aj("- {}".format(message))
        aj("")

    return "\n".join(lignes)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def construire_parser():
    parser = argparse.ArgumentParser(
        description="Filtre un CSV d'offres d'emploi et génère une synthèse Markdown.",
        epilog="Sans -m, la liste MOTS_CLES définie en haut du script est utilisée.",
    )
    parser.add_argument("csv", help="chemin du fichier CSV en entrée")
    parser.add_argument(
        "-o", "--sortie", default="synthese_offres.md",
        help="fichier Markdown de sortie (défaut : synthese_offres.md)",
    )
    parser.add_argument(
        "-m", "--mot-cle", action="append", dest="mots_cles", metavar="MOT",
        help="mot-clé à chercher ; répétable, remplace la liste du script",
    )
    parser.add_argument(
        "--croissant", action="store_true",
        help="trier du plus ancien au plus récent",
    )
    parser.add_argument(
        "--strict", action="store_true",
        help="sortir en erreur si des anomalies ont été détectées",
    )
    return parser


def main(argv=None):
    securiser_console()
    args = construire_parser().parse_args(argv)
    mots_cles = args.mots_cles or MOTS_CLES

    try:
        offres, anomalies = lire_offres(args.csv)
    except ErreurCSV as exc:
        print("Erreur CSV : {}".format(exc), file=sys.stderr)
        return 2
    except OSError as exc:
        print("Erreur de lecture : {}".format(exc), file=sys.stderr)
        return 2

    try:
        retenues = filtrer(offres, mots_cles)
    except ValueError as exc:
        print("Erreur de filtrage : {}".format(exc), file=sys.stderr)
        return 2

    retenues = trier(retenues, recent_dabord=not args.croissant)

    contenu = generer_markdown(
        retenues, mots_cles, len(offres), anomalies,
        source=args.csv, recent_dabord=not args.croissant,
    )

    sortie = Path(args.sortie)
    try:
        if not sortie.parent.exists():
            sortie.parent.mkdir(parents=True, exist_ok=True)
        sortie.write_text(contenu, encoding="utf-8")
    except OSError as exc:
        print("Impossible d'écrire {} : {}".format(sortie, exc), file=sys.stderr)
        return 2

    # Messages console en ASCII : lisibles sur n'importe quelle page de codes.
    print("{} offre(s) retenue(s) sur {} -> {}".format(
        len(retenues), len(offres), sortie))
    if anomalies:
        print("{} anomalie(s) - detail dans le rapport".format(len(anomalies)),
              file=sys.stderr)
        if args.strict:
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
