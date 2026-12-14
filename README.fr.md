# Romande Energie – suivi des coûts d'électricité dans Home Assistant

*[English version](README.md)*

Transforme les compteurs d'énergie que tu as déjà dans Home Assistant (lecteur P1 /
compteur intelligent, Shelly, onduleur…) en **coûts en CHF**, avec les positions d'une
facture d'électricité suisse : énergie, utilisation du réseau, taxes fédérales,
cantonales et communales, frais fixes mensuels et TVA, ainsi que le **revenu de
reprise** de l'injection solaire avec les garanties d'origine.

Pensé pour les clients de **Romande Energie** (Vaud) – heures pleines / creuses, prix de
reprise par trimestre, bonus GO – mais chaque prix est une option : l'intégration
convient à tout distributeur suisse qui facture de la même manière. Projet indépendant,
sans lien avec Romande Energie.

## Fonctions

- **Tarif simple ou double** (HP / HC), avec ton horaire, un capteur de jours ouvrables
  facultatif (jours fériés) ou les registres tarifaires du compteur.
- **Coût d'achat** du jour / du mois / de l'année / total, HP et HC.
- **Revenu de reprise** du jour / du mois / du trimestre / de l'année / total, avec
  garanties d'origine été / hiver, TVA facultative, **prix de marché dynamique** (prix au
  quart d'heure, EUR ou CHF) et estimation du complément de rétribution minimale.
- **Prix actuels** (achat et reprise) avec le détail dans les attributs.
- **Frais fixes mensuels** et **facture estimée du mois**.
- **Prévision de facture** (mois, trimestre ou année) : partie mesurée tirée de
  l'historique, reste projeté d'après l'année précédente ou les jours récents.
- Action `romande_energie_costs.estimate_costs` pour calculer n'importe quelle période.
- Les totaux sont utilisables dans le tableau de bord Énergie.
- Français et anglais.

## Installation

### Marketplace (Home Assistant 2026.11+) ou HACS

[![Open in the Marketplace](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=Patslayer1072&repository=ha-romande-energie&category=integration)

1. **Paramètres → Marketplace**, rechercher **Romande Energie Costs** (avec HACS : ouvrir HACS et le
   rechercher), ou utiliser le bouton ci-dessus.
2. L'installer, puis redémarrer Home Assistant.

S'il n'apparaît pas dans la recherche, ajouter le dépôt soi-même : **Paramètres →
Marketplace → Ajouter depuis un lien** (ou HACS → ⋮ → Dépôts personnalisés), coller
`https://github.com/Patslayer1072/ha-romande-energie`, type *Intégration*.

À la main : copier `custom_components/romande_energie_costs` dans `/config/custom_components/`, puis redémarrer.

### Configuration

1. **Paramètres → Appareils et services → Ajouter une intégration → Romande Energie Costs** :
   type de tarif, compteur d'achat (et registre HC), compteur d'injection.
2. **Configurer** : recopier les prix de la facture ou de la fiche tarifaire de ta commune.
   **Tous les prix sont à 0 au départ**, volontairement : rien n'est deviné.

Les prix changent chaque année : mets les options à jour en janvier. Les coûts déjà
comptés sont conservés.

## Entités et action

Voir le [README anglais](README.md#entities) pour la liste complète des capteurs et un
exemple de l'action `estimate_costs`.

## Licence

[MIT](LICENSE)
