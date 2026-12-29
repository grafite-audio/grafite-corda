# Architettura

## Idea di fondo

Un suono è il risultato di tre parti in cascata:

```
eccitazione  →  corda (forza al ponticello)  →  tavola (radiazione)
```

Il modello è lineare, quindi ogni passaggio è una convoluzione e si può calcolare separatamente. Il programma sfrutta questa proprietà: la parte costosa (la corda) si calcola una volta per nota, mentre il colpo si applica durante l'ascolto. Per questo le manopole dell'eccitazione rispondono subito.

## Componenti

```mermaid
flowchart LR
    subgraph Browser
        UI[Controlli e grafici] --> WA[Web Audio]
        MIDI[Web MIDI] --> WA
    end
    subgraph Python
        APP[corda_app.py] --> MOT[motore.py]
        APP --> BAN[banco.py]
    end
    UI <-- HTTP locale --> APP
    APP --> C[(configurazioni/)]
    BAN --> B[(banchi/)]
```

| File | Responsabilità | Non deve |
| --- | --- | --- |
| `motore.py` | parametri, fisica, volume, analisi | conoscere server, file o browser |
| `banco.py` | formato `.gbk`; utilizzabile da solo | conoscere il modello fisico |
| `corda_app.py` | HTTP, memoria delle note, salvataggi, esportazione | contenere formule |
| `web/app.js` | controlli, audio, MIDI, grafici | contenere fisica, salvo le tre funzioni indicate sotto |
| `web/index.html`, `web/app.css` | struttura e aspetto | |

## Una sola descrizione dei parametri

`PARAMETRI`, in `motore.py`, elenca ogni controllo: nome, intervallo, valore iniziale, unità, spiegazione. La usano la validazione, l'interfaccia (via `/api/schema`) e i file salvati.

Il campo `vivo` decide il comportamento:

| `vivo` | Effetto | Esempi |
| --- | --- | --- |
| `True` | applicato nel browser durante l'ascolto | forza, contatto, smorzatore, uniforma |
| `False` | cambia l'impronta e fa ricalcolare le note | rigidità, tavola, perdite |

L'**impronta** è un codice ricavato dai soli parametri non vivi, dalla frequenza di campionamento e dalla versione del motore. Identifica un insieme di note: due configurazioni con la stessa impronta condividono i calcoli.

## Che cosa succede quando muovi una manopola

**Parametro vivo:** il browser aggiorna grafici e guadagni. La nota successiva usa il nuovo valore. Il server non ricalcola le note, solo l'analisi mostrata.

**Parametro non vivo:**

1. Dopo 200 ms di pausa il browser invia i parametri a `/api/prepara` e riceve l'impronta.
2. Chiede la risposta della tavola, poi le note, tre alla volta: prima quelle premute, poi le più vicine all'ultima suonata.
3. Se nel frattempo arriva un'altra modifica, le richieste vecchie vengono interrotte. Il server rifiuta quelle superate con il codice 409.

Il browser conserva gli ultimi tre insiemi di note, quindi passare tra A e B è immediato.

## Catena audio nel browser

```
nota (AudioBuffer) → colpo (Convolver) → guadagno → tavola (Convolver) → volume → protezione → uscita
└──────────────── per ogni voce ─────────────────┘   condivisa
```

- La tavola è una sola per tutte le voci: continua a risuonare quando un tasto viene lasciato.
- Lo smorzatore agisce sul guadagno della singola voce.
- Le voci simultanee sono al massimo 40, poi si smorza la più vecchia.
- La protezione è lineare fino a 0,8 e poi satura dolcemente. Riguarda solo l'ascolto.

## Funzioni presenti in due linguaggi

Tre formule esistono sia in Python sia in JavaScript, perché servono all'esportazione e all'ascolto. **Vanno modificate insieme.**

| Python (`motore.py`) | JavaScript (`app.js`) |
| --- | --- |
| `eccitazione` | `eccitazione` |
| `volume` | `volumePercepito` |
| `guadagno` | `guadagno` |

## MIDI

Usa Web MIDI, quindi non servono librerie Python. `messaggioMidi` traduce i messaggi in `premi` e `rilascia`, le stesse funzioni di mouse e tastiera. Le note premute sono registrate per dispositivo: se uno viene scollegato, le sue note vengono rilasciate e non restano appese.

| Messaggio | Effetto |
| --- | --- |
| Note On / Off | nota, con dinamica |
| CC 64 | pedale, acceso da 64 in su |
| CC 120 / 123 | silenzio immediato / rilascio di tutte le note |
| Pitch bend | ±2 semitoni |

## Server

Gira su `127.0.0.1`, con un thread per richiesta. Calcola al massimo quattro note insieme.

| Percorso | Metodo | Funzione |
| --- | --- | --- |
| `/api/schema` | GET | parametri, configurazioni di fabbrica, costanti |
| `/api/prepara` | POST | attiva una configurazione, restituisce l'impronta |
| `/api/nota?id=&m=` | GET | risposta di una nota, binaria |
| `/api/tavola?id=` | GET | risposta della tavola, binaria |
| `/api/analisi` | POST | spettro, parziali, decadimento |
| `/api/configurazioni`, `/api/salva`, `/api/carica`, `/api/importa` | | configurazioni |
| `/api/esporta`, `/api/esportazione`, `/api/annulla` | | avvio, stato, interruzione dell'esportazione |

Le risposte binarie contengono: lunghezza del JSON (uint32), JSON, campioni `float32`.

**Memoria:** al massimo sei configurazioni e circa 500 MB di note; poi si scartano le meno recenti.

**Sicurezza:** il server accetta solo richieste con host e origine locali. Quelle che modificano qualcosa richiedono un'intestazione dedicata, che altri siti non possono aggiungere. I nomi dei file non possono contenere percorsi.

**Scritture:** configurazioni e banchi vengono scritti su un file temporaneo e poi rinominati, quindi non restano file a metà.
