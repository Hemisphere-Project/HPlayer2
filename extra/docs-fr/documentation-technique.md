# Lecteur HPlayer2 (RastaOS 7.5.1) — documentation technique

> **v4, 17/12/2026** — pour un coordinateur technique, pas un développeur (PDF, `render.py`).
> v4 : cadence automatique (`auto-refresh` actif par défaut, §5) et page en https sur `:443` (§6),
> tels que l'image 7.5.1 les livre (HPlayer2 tag `rastaos-7.5.1` : `3225f82`, `330116c`, `fb91477`,
> pas encore sur master).
> v3 : la page web `:80` supprime, renomme et télécharge chaque média (§4, vérifié dans Chromium
> sur la page du profil `biennale`, HPlayer2 `master@ff443ce`).
> Sources : HPlayer2 `master@4ad8c88` (`profiles/biennale.py`, `core/engine/bootconf.py`,
> `extra/boot/`, `extra/biennale26-bringup.md` § réutilisation 7.5.1), Pi-tools `2026@6355810`
> (README des modules, `image/rastaos-bake`, webconf), Runbooks `rastaos-roles/README.md`, knowledge
> `rpi/*` (plafond 1080p, mode HDMI par écran). Ce cartouche disparaît du PDF.

## 1. Matériel

- Raspberry Pi 3B+. Carte SD gravée par le banc : `boot` (FAT) · `root` · `/data` · `flightbox`
  (~512 Mo, anneau de journal brut, sans système de fichiers : rien à monter ni à réparer, son
  absence ne gêne jamais le démarrage). Carte plus ancienne : fichier `/data/.flightbox` à la place.
- Horloge temps réel **DS3231** (RTC) : RastaOS 7.5 livre son overlay **commenté**. Sur un
  lecteur qui en a une, vérifier que `dtoverlay=i2c-rtc,ds3231` est actif dans `/boot/config.txt`
  — sans lui, pas d'heure fiable et pas de planning.
- **Nom** : `player-NNN` = nom d'hôte = SSID du hotspot = étiquette. Il est fixé par la ligne
  `hostrename@player-NNN` de `/boot/starter.txt` ; la webconf (panneau **NAME**) la modifie.
  Effet au redémarrage suivant.
- Options USB : module radio Nowde, radar LD2450, carte son, clé Wi-Fi (synchro), adaptateur DMX
  FTDI, clé de médias.

## 2. Logiciel

- RastaOS 7.5.1 (image de référence), lecteur HPlayer2 profil `biennale`, outils Pi-tools.
- `/boot/starter.txt` liste les services lancés au démarrage. Avec `hplayer2@auto`, le profil est
  choisi par `/boot/hplayer2.conf` (`profile = default` refait de la carte un lecteur générique) ;
  avec `hplayer2@biennale`, le profil est imposé et la clé `profile` ignorée.
- **Racine en lecture seule** (`rorw`) : `/` et `boot` montés `ro`, `/data` seul inscriptible,
  journaux en RAM. Modifier à la main : `rw`, éditer, `ro` (compteur partagé ; `ro -f` force).
- Médias : `/data/media` et la clé USB (`/data/usb`). Réglages enregistrés :
  `/data/hplayer2-biennale.cfg`.
- Heure : RTC si présente ; sinon une horloge « plancher » sauvée dans `/data`, avancée par
  `datesync` (HTTP) quand le réseau le permet.
- **Turbo** (`force_turbo=1` + `arm_boost=1`) : **désactivé par défaut** depuis RastaOS 7.5 — il
  bloque tous les cœurs à la fréquence maximale, chaleur comprise. Par carte, si besoin :
  décommenter dans `/boot/config.txt`.

## 3. Rôle d'un lecteur — `/boot/hplayer2.conf`

Un seul fichier décide du rôle ; absent = **lecteur seul**, jamais une erreur. Une clé inconnue est
signalée et ignorée, un fichier mal formé est lu comme absent.

| section | clés | valeurs |
|---|---|---|
| `[player]` | `profile` | `biennale` · `default`… (avec `hplayer2@auto`) |
| `[sync]` | `iface` · `role` · `wall` | `eth0`/`wlan0`/`wlan1`/`auto`/`none` · `master`/`slave`/`none` · `yes`/`no` |
| `[schedule]` | `enabled` · `require_rtc` · `open` · `close` · `days` · `reboot` | `days` = 7 chiffres, lundi en premier |
| `[interfaces]` | `nowde` (oui par défaut) · `radar` · `dmx` (non par défaut) | `yes`/`no` |
| `[nowde]` | `link` · `serial` | `auto`/`midi`/`serial` · chemin du port |

- `iface = auto` (ou un rôle sans `iface`) : `wlan0` puis `wlan1`, **jamais `wint`** (la radio du
  hotspot). Un rôle dont l'interface manque joue **seul**, avec une ligne `!!!` au journal.
- Les interrupteurs s'appliquent à chaque démarrage. Les horaires du planning ne sont que des
  **valeurs initiales** : le profil enregistre ses réglages dès le premier démarrage, et ensuite
  c'est l'enregistrement qui gagne (volume, planning, réglages radar, tout ce que la page web règle).
- **Revenir à `/boot`** : arrêter le lecteur, effacer `/data/hplayer2-biennale.cfg`, le relancer.
- Exemples : HPlayer2 `extra/boot/hplayer2-biennale-{solo,master,slave,wlan0-master,wlan0-slave}.conf`
  (l'image 7.5.1 livre `solo`).

## 4. Lecture

- Boucle = **tous les médias** de `/data/media` et `/data/usb`, sous-dossiers compris, **triés par
  chemin** (`01_`, `02_`… fixent l'ordre et l'index de synchro). Dossiers cachés, corbeille et
  dossiers système Windows ignorés. Un seul fichier = boucle sans noir.
- **`0_mire.mp4`** (livrée avec l'image) : repli, jouée seulement quand la carte n'a aucun autre
  média ; elle sort de la boucle dès qu'un média arrive.
- Média ajouté ou retiré (upload, clé USB) : la boucle repart **seulement si sa liste change** ; un
  autre fichier (conduite DMX…) ne l'interrompt jamais. Un lecteur arrêté à la main le reste.
- Page web `:80` sans contrôles de playlist : ce qui est sur la carte est le spectacle. Elle gère
  les médias : badge **upload** du dossier ; sur chaque fichier, supprimer, renommer, télécharger
  (la sélection multiple, et son bouton *delete*, restent masqués).
- *loop-gap* : noir + silence en fin de liste ; *volume-link* (maître) : `off`/`absolute`/`relative`.
- **Radar** LD2450 (si `radar = yes`) : les pièces vont dans un dossier `oneshot/` (ex.
  `/data/media/oneshot/1_piece.mp4`), hors boucle ; une entrée dans le champ en joue une. Une carte
  qui n'a que des `oneshot/` reste muette jusqu'au passage de quelqu'un. Seul le boîtier C3 de
  production est reconnu ; un autre boîtier se déclare dans les réglages (`radar-filter`).
  Avant 7.5.1, tout nom `1_`…`9_` était un one-shot, radar ou pas.
- **DMX** (si `dmx = yes`) : conduite `<média>.dmx` à côté du média, sur adaptateur FTDI.
- Planning : inactif sans RTC (`require_rtc`), lecteur alors toujours « ouvert ». Désactivé tant
  que la page web (ou `enabled = yes`) ne l'active pas.
- Format : MP4 H.264, **1080p au plus** — au-delà le décodeur matériel abandonne, le lecteur passe
  en décodage logiciel et devient injoignable. Réencodage qui marche : 1080p, H.264 High 4.1, GOP
  1 s, ~10 Mb/s.

## 5. Affichage HDMI

- Mode de base **CEA 16** (1080p 60 Hz), `hdmi_drive=2` (HDMI avec son), `config_hdmi_boost=7`
  (signal renforcé pour les câbles longs).
- **Renégociation au démarrage** (`hdmi-rehandshake`) : attend jusqu'à 20 s que l'écran réponde,
  impose le mode explicite (`tvservice -e`) — un écran allumé en même temps que le lecteur
  peut sinon rester sur « mode non pris en charge ». Coût : un clignement ~3 s après le démarrage.
- **Passe tardive** à +75 s et +150 s : si aucun écran n'était là au démarrage et qu'il y en a
  un maintenant, renégocie et relance le lecteur.
- **Veille de jour** : toutes les 60 s à partir de +180 s ; renégocie seulement quand un écran
  disparu revient. **Ne relance jamais le lecteur.** Plafonds : pas deux fois en 90 s, 3 fois
  par 10 min, 20 fois par démarrage — au-delà, c'est un problème matériel.
- **Cadence automatique** (`auto-refresh`, **actif par défaut depuis 7.5.1**) : à la première
  lecture d'un média, l'écran bascule à chaud sur un multiple de sa cadence (25/50 i/s → **CEA 31**,
  50 Hz ; 30/60 → CEA 16 ; 24 → CEA 32 si l'écran l'annonce), puis le média est relu : 1 à 2 s de
  noir. **Display › auto-refresh** : `0` fixe · `1` relecture (défaut) · `2` relance (~5 s). Cadences
  mêlées = une bascule à chaque changement. En synchro, la synchro rattrape la bascule. Le réglage
  enregistré d'une carte l'emporte ; mode de base (et `0`) : `/boot/config.txt`, bloc `[pi3]`.
- Écran récalcitrant : essayer le mode à chaud (`tvservice -e "CEA 4 HDMI"`), lire ce qu'il
  annonce (`tvservice -m CEA`) avant de changer de mode ; un petit moniteur (DVI) veut `hdmi_drive=1`.
- **Piège** : le panneau **DISPLAY** de la webconf ne connaît que les modes « PC » (DMT) et n'écrit
  que le numéro de mode. Sur une carte en CEA il affiche 16 comme « 1024x768 », et y choisir
  « 1080p » écrirait un mode CEA faux. Changer de mode : `config.txt`, pas ce panneau.

## 6. Réseau

- **Hotspot par carte** (radio `wint`) : SSID = nom du lecteur, 5 GHz, lecteur en `10.0.0.1` ; clé
  dans `boot/wifi/wint-hotspot.nmconnection` (jamais recopiée dans un document).
- **Profils Wi-Fi** : fichiers NetworkManager dans `boot/wifi/` (ou une clé USB sous `wifi/`),
  appliqués au démarrage ou par `setnet`. `boot/wifi` fait autorité : un profil absent de ce
  dossier est écarté (déplacé, jamais effacé) ; une clé USB ne fait qu'ajouter.
- **eth0** : DHCP qui ne renonce jamais (un serveur DHCP revenu plus tard est repris sans
  redémarrage) + adresse IPv6 lien-local toujours joignable depuis un portable en direct.
- Pages : lecteur `:80`, et `:443` (certificat auto-signé par carte, `/data/var/hplayer2-tls`) ;
  webconf `:4038`, http seul (NAME, WIFI, DISPLAY, SYNC), dans la page par **Settings** (en https :
  un lien).

## 7. Synchronisation

- Groupe = un **maître** (`10.1.0.1`, il émet le réseau de synchro) + des **esclaves**, sur un
  même lien : câble `eth0` (mur) ou clé Wi-Fi `wlan0` (SSID `synclink-<canal>`, **un canal par
  site**). Jamais sur `wint`, réservée au hotspot.
- Réglage : webconf, panneau SYNC (interface, mode, canal) — écrit les profils dans `boot/wifi`
  (marqueurs `<iface>-sync-AP|STA`) ; ou `[sync]` dans `/boot/hplayer2.conf`.
- `wall = yes` : verrouillage image par image continu (horloge commune + rattrapage). Un esclave
  arrivé en retard rejoint la boucle du maître.
- Sans maître, ou sans son interface (clé Wi-Fi absente), un lecteur joue seul.
- **Jardin / audio extérieur — radio Nowde** (ESP-NOW, nœud USB) : le rôle vient du **nœud**, pas
  du lecteur. Nœud maître (AtomS3, écran) : le lecteur joue sa boucle et diffuse index, position
  et état ; nœud esclave (AtomS3 Lite) : le lecteur suit — l'index choisit le clip, l'horloge
  MIDI (MTC) cale la position. **Contrat de contenu** : préfixes numériques sur chaque lecteur
  (`01_…` maître et esclaves), même index = même plan, même durée. Volume : `absolute` seulement
  (`relative` refusé sur un maître Nowde). Sans nœud branché, le module attend.

## 8. Audio — `audiohub`

- Le lecteur ne joue que dans une boucle audio interne ; chaque sortie est un relais indépendant :
  **jack** (toujours, mixage stéréo) · **HDMI** (voies 1-2, coupable) · **USB** (branchement à chaud,
  voies 1:1).
- Commandes : `audiohub status` · `audiohub test [jack|hdmi|usb]` · `audiohub mute|unmute hdmi`.
  Réglage persistant : `/data/audiohub.conf` (`mute=hdmi`, `latency_us`).

## 9. Journaux et diagnostic

- Par défaut **rien n'est écrit sur la carte** : journaux en RAM, perdus au redémarrage.
- Toujours, en RAM et lisible en ssh pendant que le lecteur tourne : le journal système et la
  ligne d'état `blackbox` (une par minute).
- **`diag` armé** (pour enquêter sur un lecteur précis) : export horaire du journal, archive
  `blackbox` et instantanés d'anomalie, écrits dans la `flightbox`, plafonnés.
  - `diag arm [heures]` (72 h par défaut, 336 max — heures *sous tension*, l'horloge n'étant pas
    fiable après une coupure) · `diag status` · `diag disarm`.
- **Relire la flightbox** : sur le lecteur, `flightbox status` puis `flightbox dump [N]` (les N
  derniers enregistrements, du plus ancien au plus récent). Carte rapportée, dans un lecteur de
  carte sous Linux : le script `flightbox` de Pi-tools sur la 4ᵉ partition,
  `FLIGHTBOX_DEVICE=/dev/sdX4 flightbox dump`.
- `usbfix` : chien de garde USB — un périphérique (Nowde) bloqué est réinitialisé en quelques
  secondes au lieu de figer le lecteur. Trace : `journalctl -t usbfix`. Maintenance USB :
  `touch /run/usbfix.inhibit`, puis l'effacer.

## 10. Remettre une carte à zéro

- **Préféré** : reflasher l'image de référence 7.5.1.
- Réglages seuls : arrêter le lecteur, effacer `/data/hplayer2-biennale.cfg`, relancer (§3).
- Sur place, carte entière : renommer (webconf NAME, ou `hostrename@` dans `/boot/starter.txt`),
  retirer les profils de synchro (`boot/wifi/wlan0-sync-*` **et** leur copie active), mettre les
  médias de côté (`/data/media.parked-<nom>`), remettre la mire, redémarrer.
