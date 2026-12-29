# Modello fisico

Il codice è in `motore.py`. Il modello deriva da `corda_th_v4.py`.

## 1. Corda

Lo stato in un punto è `[y, F]`: spostamento e forza trasversale. Un tratto omogeneo lungo `L` lo trasforma con la matrice di Thomson-Haskell, la stessa delle onde SH a incidenza verticale:

```
P = |  cos kL         sin kL / Z |        Z = (T + EI k²) k
    | -Z sin kL       cos kL     |
```

Il numero d'onda `k` segue la relazione della corda rigida:

```
EI k⁴ + T k² = μ ω²
```

La rigidità `EI` rende le parziali crescenti: `f_n = n f₀ √(1 + B n²)`, con `B = π² EI / (T L²)`, a meno di una correzione che mantiene esatta la prima. Il campo evanescente vicino agli estremi è trascurato.

**Perdite.** `ω²` diventa `ω² − 2jω(b₁ + b₂ k²)`: `b₁` agisce ovunque (*Perdite corde*), `b₂` cresce con la frequenza (*Perdite acute*).

## 2. Punto di battuta e ponticello

Il punto di battuta, alla frazione `b` dal ponticello, divide la corda. Con ponticello rigido un impulso unitario produce la forza:

```
F_i = sin(k(1 − b)L) / sin(kL)
```

Il ponticello reale cede, ed è comune a tutte le corde della nota: `y = C ΣF`. La forza totale diventa:

```
        Σ F_i
F = ─────────────────        A_i = Z cot(kL)
     1 + C Σ A_i
```

Dal denominatore nascono battimenti e doppio decadimento, senza imporli. Con *Corde libere* la somma `ΣA` comprende anche tutte le altre note.

Nel codice seni e coseni sono scritti con esponenziali decrescenti, perché con perdite forti darebbero overflow.

## 3. Tavola

È una somma di modi, con frequenza `ω_m`, fattore `Q`, massa `M` e radiazione `r` (una per canale):

```
C(ω) = Σ 1 / (M (ω_m² − ω² + jω ω_m/Q))          cedevolezza
R(ω) = Σ −ω² r / (M (ω_m² − ω² + jω ω_m/Q))      radiazione
```

I modi sono distribuiti in modo casuale ma ripetibile (*Variante*). `C` agisce sulle corde, `R` produce il suono.

**Nel tempo discreto** ogni modo è un risonatore con poli esatti e doppio zero a frequenza nulla:

```
H(z) = g (1 − z⁻¹)² / (1 + a₁ z⁻¹ + a₂ z⁻²)
```

Il doppio zero è indispensabile: senza, i residui di 160 modi alle basse frequenze coprono il segnale.

## 4. Eccitazione

| Tipo | Forma |
| --- | --- |
| Martelletto | `sin(πt/τ)^forma`, di durata `τ` |
| Plettro | gradino smussato in `τ`, con perdita lenta (20 ms) per evitare la componente continua |
| Impulso | un solo campione |

La durata è interpolata tra *Contatto bassi* e *Contatto acuti*, e moltiplicata per `dinamica^(1 − 2·forza)`: suonando forte il colpo si accorcia e il suono è più brillante. *Taglio* aggiunge un passa-basso gaussiano.

## 5. Dal dominio della frequenza al suono

Si calcola `F(ω)` e si applica la FFT inversa. Per evitare che la coda della nota rientri all'inizio, la frequenza ha una piccola parte immaginaria, compensata alla fine: è lo stesso accorgimento del metodo della riflettività. Un passa-basso a 10 kHz, con ritardo di 0,2 ms, limita la banda.

La nota viene tagliata dove scende sotto la soglia (−80 dB) e sfumata.

## 6. Volume percepito

Due note con la stessa energia non sembrano ugualmente forti. Il volume di una nota è calcolato così:

1. si prende la risposta di corda e tavola nei primi istanti, con peso `exp(−t / 50 ms)`;
2. la si pesa con la **curva A**, che riproduce la minore sensibilità dell'orecchio ai bassi, con un minimo di −20 dB;
3. si somma l'energia in 72 bande, moltiplicata per lo spettro del colpo a forza media.

La divisione in bande permette di aggiornare il volume subito quando cambia il colpo, senza ricalcolare le note.

Il guadagno finale è:

```
G = (livello / v₀) · (v₀ / v)^uniforma · 10^(pendenza · x / 20)
```

`v` è il volume della nota, `v₀` quello del Do4, `x` la distanza dal Do4 (l'intera tastiera vale 1).

È un'approssimazione pratica, non un modello completo della percezione: per i ritocchi c'è *Bassi / acuti*.

## 7. Approssimazioni

| Trascurato | Conseguenza |
| --- | --- |
| Compressione non lineare del feltro | la durata del contatto è imposta, non calcolata |
| Moto della corda durante il colpo | il martelletto non "sente" la corda che torna |
| Vibrazioni longitudinali | manca parte del carattere metallico dei bassi suonati forte |
| Variazioni di tensione con l'ampiezza | l'intonazione non dipende dalla forza |
| Polarizzazione orizzontale | il doppio decadimento viene solo dai gruppi di corde |
| Corda già in moto | ribattendo una nota, la precedente viene smorzata |
| Rumori meccanici e sala | suono asciutto |

I valori iniziali sono plausibili per ogni strumento, non misurati.
