# IN&motion pour Home Assistant

<!-- ha-marketplace:exclude-start -->
[![release](https://img.shields.io/github/v/release/bartolije/ha-inemotion)](https://github.com/bartolije/ha-inemotion/releases)
[![ci](https://github.com/bartolije/ha-inemotion/actions/workflows/ci.yml/badge.svg)](https://github.com/bartolije/ha-inemotion/actions)
<!-- ha-marketplace:exclude-end -->

Intégration **non officielle** pour l'airbag [IN&motion](https://www.inemotion.com) (boîtier In&box et gilets
compatibles, par exemple Ixon). Ton compte My In&box et ta In&box apparaissent dans Home Assistant :

- 🛡️ le **mode de détection** de l'abonnement (route, piste, tout-terrain, équitation…)
- ☁️ la **dernière synchronisation** de la In&box avec le cloud
- 🏍️ les **kilomètres** des 12 derniers mois et du mois en cours
- 💳 l'**adhésion** : statut et date du prochain renouvellement, et l'abonnement à l'**appel d'urgence eCall**
- 🎈 le **nombre de gonflages** et la date du dernier
- 🔋 avec du Bluetooth près de la In&box : **batterie**, **en charge**, **état** (inactive, portée, en
  synchronisation…), **progression de la synchronisation** et **mode réellement actif** dans la In&box

Idées d'usage : être prévenu quand l'adhésion approche du renouvellement, quand la batterie est basse en rentrant
au garage, ou quand une synchronisation n'est pas allée au bout ; suivre ses kilomètres de la saison sur un
tableau de bord.

## Exemples d'automatisations

<details>
<summary>Prévenir quand la batterie de la In&box est basse</summary>

```yaml
triggers:
  - trigger: numeric_state
    entity_id: sensor.in_box_battery
    below: 20
actions:
  - action: notify.notify
    data:
      message: "In&box à {{ states('sensor.in_box_battery') }} % : pense à la recharger."
```

</details>

<details>
<summary>Rappel une semaine avant le renouvellement de l'adhésion</summary>

```yaml
triggers:
  - trigger: template
    value_template: >
      {{ (as_datetime(states('sensor.in_motion_membership_renewal')) - now()).days == 7 }}
actions:
  - action: notify.notify
    data:
      message: "L'adhésion IN&motion se renouvelle dans 7 jours."
```

</details>

## Installation

[![Ouvrir dans la Marketplace de Home Assistant](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=bartolije&repository=ha-inemotion&category=integration)
[![Ajouter l'intégration IN&motion](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=inemotion)

1. Dans Home Assistant (2026.12 ou plus récent) : le premier bouton ci-dessus ouvre l'intégration dans la
   **Marketplace** (sinon **Paramètres → Marketplace**, chercher *IN&motion*) ; installer, puis redémarrer.
   Sans la Marketplace : copier `custom_components/inemotion` dans le dossier `custom_components` de la
   configuration.
2. Le second bouton, ou **Paramètres → Appareils et services → Ajouter une intégration → IN&motion**.
3. Saisir l'e-mail et le mot de passe du compte My In&box. Le mot de passe sert une seule fois : seuls les jetons
   de session sont conservés, et ils se renouvellent seuls.

Une In&box qui se réveille près de Home Assistant est aussi **découverte** par le Bluetooth et propose
l'intégration.

## Avec ou sans Bluetooth

| | Sans Bluetooth | Avec Bluetooth |
|---|---|---|
| Mode, dernière synchro, kilomètres, adhésion, eCall, gonflages | ✅ (cloud) | ✅ |
| Batterie, en charge, état, progression de la synchro, mode réellement actif dans la In&box | — | ✅ quand la In&box se réveille à portée |

Le Bluetooth demande un adaptateur sur la machine Home Assistant ou un
[proxy Bluetooth ESPHome](https://esphome.io/components/bluetooth_proxy.html) **capable de se connecter**,
près de l'endroit où la In&box est rangée. Sans lui, les entités Bluetooth ne sont pas créées.

## Comment les données sont mises à jour

- **Cloud** : toutes les 30 minutes. La In&box n'envoie ses trajets qu'en se synchronisant (wifi), donc la dernière
  synchronisation et les kilomètres avancent à ce rythme-là.
- **Bluetooth** : la In&box **dort au repos**, même branchée, et ne se montre qu'une fois **bougée**. À chaque
  réveil à portée, Home Assistant s'y connecte quelques secondes (une fois toutes les 5 minutes au plus), lit les
  valeurs et se déconnecte. Les valeurs restent affichées entre deux réveils ; *Dernière lecture Bluetooth* en
  donne l'âge.

## Limites connues

- Pas de position : ni le service IN&motion ni la In&box ne la donnent à Home Assistant.
- Batterie et charge : valeurs du dernier réveil, pas en continu (la In&box dort au repos).
- Changer de mode depuis Home Assistant n'est pas encore possible.
- L'intégration utilise le même service que l'appli My In&box, sans API publique documentée : une évolution de
  l'appli peut la casser.

## Dépannage

- *E-mail ou mot de passe incorrect* : vérifier les mêmes identifiants dans l'appli My In&box.
- Pas d'entités Batterie / État : aucun adaptateur ou proxy Bluetooth capable de se connecter n'a été trouvé.
  En ajouter un, puis recharger l'intégration.
- Batterie jamais mise à jour : la In&box ne se réveille pas à portée ; la bouger près du proxy. L'appli du
  téléphone, connectée à la In&box, peut aussi l'occuper : fermer l'appli pour tester.
- Les diagnostics (menu ⋮ de l'intégration) masquent e-mail, noms, jetons, identifiants et numéros de série.

## Désinstallation

**Paramètres → Appareils et services → IN&motion → ⋮ → Supprimer**, puis désinstaller depuis la Marketplace.
Rien n'est modifié sur le compte IN&motion.

## Qualité

L'intégration déclare l'[échelle de qualité des intégrations Home Assistant](https://developers.home-assistant.io/docs/core/integration-quality-scale/)
dans [`custom_components/inemotion/quality_scale.yaml`](custom_components/inemotion/quality_scale.yaml) :

- 🥉 Bronze : **16 / 18** règles, les 2 autres exemptées (aucune action de service)
- 🥈 Argent : **8 / 10** règles, les 2 autres exemptées (aucune action de service, aucune option)
- 🥇 Or : **19 / 21** règles, les 2 autres exemptées (l'adresse Bluetooth n'est pas conservée ; la seule
  action demandée, se reconnecter, passe par la réauthentification)
- 🏆 Platine : **3 / 3** règles

Le tout vérifié à chaque demande de fusion par la CI : mypy `--strict` et 32 tests (99 % de couverture,
chaque module au-dessus de 95 %, le parcours de configuration à 100 %), plus les validations officielles
`hassfest` et HACS (tests aussi lancés chaque semaine contre la dernière version de Home Assistant). C'est une
auto-évaluation : Home Assistant n'audite l'échelle de qualité que pour les intégrations officielles.

<details>
<summary>Référence des entités</summary>

| Appareil | Entité | Source |
|---|---|---|
| Compte | Adhésion, Renouvellement de l'adhésion, Appel d'urgence eCall, Distance (12 mois), Distance ce mois-ci, Gonflages, Dernier gonflage, Factures impayées | cloud |
| In&box | Mode de détection, Dernière synchronisation | cloud |
| In&box | Batterie, En charge, État, Mode dans la In&box, Progression de la synchronisation, Micrologiciel (désactivé par défaut), Dernière lecture Bluetooth | Bluetooth |

</details>

Projet indépendant, sans lien avec IN&motion. Licence MIT.
