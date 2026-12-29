# Formati dei file

## Configurazione (`.json`)

```json
{
  "format": "corda.configurazione",
  "version": 1,
  "engine": 2,
  "name": "Gran coda",
  "parameters": { "ecc_tipo": "martelletto", "forza": 50.0, "...": 0 }
}
```

- `version` è la versione del formato, `engine` quella del motore che l'ha creata.
- I parametri mancanti prendono il valore iniziale; quelli sconosciuti o fuori intervallo sono rifiutati.
- Le configurazioni con `engine` 1 si aprono: `uniforma` e `pendenza`, se erano ai valori iniziali di allora, vengono portati a quelli attuali, perché il volume si misurava in un altro modo.

## Banco di note (`.gbk`)

Little-endian. Intestazione di 64 byte:

| Byte | Tipo | Significato |
| --- | --- | --- |
| 0–7 | testo | `GRAFBANK` |
| 8–11 | uint32 | versione, 1 |
| 12–15 | uint32 | riservato, 0 |
| 16–23 | uint64 | posizione della descrizione JSON |
| 24–31 | uint64 | lunghezza della descrizione JSON |
| 32–63 | | zeri |

Seguono i campioni `float32`: per ogni regione, un canale dopo l'altro. Ogni regione inizia a un multiplo di 64 byte. In fondo c'è la descrizione JSON (UTF-8); il file termina con essa.

### Descrizione

| Campo | Significato |
| --- | --- |
| `format`, `schema_version` | `grafite.sample_bank`, 1 |
| `content` | `final_audio` oppure `string_impulse` |
| `sample_rate`, `sample_type`, `layout` | es. 48000, `float32le`, `planar` |
| `generator`, `created` | origine e data |
| `configuration` | la configurazione completa, come sopra |
| `regions` | elenco dei suoni |
| `body` | tavola, solo per `string_impulse` |

### Regione

| Campo | Significato |
| --- | --- |
| `root_note`, `root_frequency` | nota MIDI e frequenza a velocità normale |
| `notes`, `velocities` | intervalli coperti, estremi inclusi |
| `gain` | guadagno da applicare in lettura |
| `force` | forza usata, da 0 a 1 (solo `final_audio`) |
| `offset`, `frames`, `channels` | posizione in byte dall'inizio del file, durata, canali |
| `sha256` | impronta dei campioni |

I campioni sono in virgola mobile e, suonando forte, possono superare 1: chi legge deve prevedere un margine.

### Leggere i due contenuti

**`final_audio`:** campioni × `gain`, che vale 1.

**`string_impulse`:**

1. campioni × `gain`;
2. convoluzione con il colpo, calcolato da `configuration` con `eccitazione` di `motore.py`;
3. per ogni modo di `body.modes`, e per ogni canale `c`:

   ```
   y_c += gain[c] · H(x)      H(z) = g (1 − z⁻¹)² / (1 + a1 z⁻¹ + a2 z⁻²)
   ```

   Se `body.type` è `none`, il segnale è già quello finale.

I coefficienti valgono solo per la frequenza di campionamento del banco. Un esempio completo è nel test `test_impulso_ricostruisce_il_suono_completo`.

Con il motore 3 in anteprima, usa `Candidate.excite` di `candidate.py`
per il plettro al punto 2. Il guadagno della regione incorpora già
l’attenuazione di 15 dB. Non applicarla due volte. Il motore del banco
è indicato in `generator.engine`. Vedi il [contratto](../../docs/PREVIEW.md).

GRAFITE non legge ancora questo formato.
