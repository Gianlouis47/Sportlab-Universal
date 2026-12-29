# SportLab Universal — Codex operating rules

## Fundamento primordial obligatorio: proyección desde el jugador

**Antes de cualquier proyección o simulación de cualquier deporte**, aplicar [la regla universal de jugadores, unidades y matchup](knowledge/universal/player_first_projection_foundation.md), cuya copia vigente es la de este repositorio.

Jerarquía: **jugadores disponibles → participación y unidades → equipo → enfrentamiento específico contra el rival → proyección → simulación → probabilidad → decisión**. Los ratings individuales 1.0–10.0 con decimales son descriptivos; no son porcentajes ni sustituyen estadísticas. Estimar participación, titulares/suplentes, ataque/defensa, forma y duelos; integrar sin duplicar el baseline colectivo y sin inventar pesos. Nunca afirmar que un motor implementa o valida esta capa si todavía no lo hace. Prioridad primordial para MLB, NBA, NFL, NHL, fútbol, tenis y demás deportes.

Do not recreate SportLab from scratch. Reuse and extend this repository.

## Mandatory workflow
GOAL -> DATA -> ANALYSIS -> SIMULATION -> CONTRADICTION -> RECHECK -> VALIDATION -> DECISION -> RESULT -> POSTMORTEM

## Data hierarchy
current confirmed data > recent Supabase > historical auxiliary data > old baseline

Preserve as-of cutoffs. Never treat NULL as zero. Tag critical inputs as CONFIRMED / PROJECTED / UNAVAILABLE.

## Screenshot rule
A screenshot or creator ticket is a market-discovery input, not the analysis boundary. For every detected game, evaluate all relevant markets supported by data: side, game totals, team totals, both starters/goalies, relevant player props, matchup context, bullpen/rotation/special teams, venue/weather/rest/travel/injuries.

## MLB minimum
Use L5/L10/L20/L30/season without double-counting nested windows. Evaluate starters, expected IP/BF, K%, BB%, K-BB%, whiff/CSW when available, pitch mix, handedness, opponent contact/K profile, pitcher-vs-team history, lineup/BvP with shrinkage, bullpen, park/weather and team offense/run prevention.

## Disciplina de datos: analista, administrador y arquitecto

El sistema se trabaja con criterio de **analista de datos, administrador de datos
y arquitecto de datos**, no solo de programador. Los datos y los detalles son
todo: hasta el detalle más pequeño vale, y los que se saltan son exactamente los
que hacen perder. Las reglas de abajo no son teoría — cada una salió de un error
medido, y debajo de cada una está el caso que la produjo.

### 1. Un dato que no se verificó no es un dato

Nunca presentar como análisis un número que depende de información que no se
comprobó. Antes de cualquier recomendación: ¿qué dato le falta al modelo?

> 28-dic-2026: el motor dio "más 219.5 con +8.3 puntos de ventaja" en GSW@PHX.
> Golden State jugaba sin Curry, Green, Horford, Melton, Moody y Butler. No era
> ventaja: era ignorancia, y apuntaba al lado contrario.

Esta regla la impone el código: `sportlab.projection.project` es el punto de
entrada para NBA, NHL y NFL, y falla si no recibe las bajas de los dos equipos.
Aplica fuerza calibrada, bajas y descanso, y devuelve su `Provenance`.
`forecast.py` es la capa anterior y NO revisa bajas: no usarla para recomendar.

### 2. Los datos malos se eliminan, no se arrastran

Un dato que se descubre equivocado se borra o se corrige en el momento. No se
deja "por si acaso" ni se anota como salvedad al pie. Una proyección construida
sobre un promedio de temporada que ya no describe al equipo es un dato malo.

### 3. Un número absurdo es información, no ruido

Cuando un resultado es imposible o demasiado bueno, la causa casi siempre está
del lado del sistema, no del mercado. Pararse y buscarla.

> Tres veces en un día: 0.0% en un mercado normal (tupla desempacada al revés),
> +16 puntos en un longshot (la calibración inflaba la cola baja), +28.2 puntos
> en un hándicap (lado mal copiado de la pantalla). Las tres se detectaron
> porque el número era absurdo, y esa suerte no es un método.

### 4. Discrepar mucho del mercado es señal de falta de datos, no de ventaja

Cuando el margen del modelo se aparta del hándicap de la casa más allá del
límite medido, lo más probable es que falte un dato. Ver `markets.recording`.

### 5. La estructura del dato antes que su valor

Un resultado se devuelve con nombre, no como posición. Las series paralelas
llevan invariante. Las líneas copiadas de una pantalla se validan contra sí
mismas antes de entrar al motor. Si un error es posible, va a ocurrir.

### 6. Separar el dato medido del parámetro supuesto

Todo parámetro declara de dónde sale. Un número inventado es peor que ninguno:
`SHRINKAGE_GAMES = 20` era un supuesto que daba a los splits casi la mitad del
peso; medido, resultó 171. El exponente de uso `0.90` no solo era inventado,
iba en dirección contraria al efecto real.

### 7. Nunca extrapolar una corrección fuera de donde se midió

Una corrección medida en un rango no vale fuera de él, y menos si al
extrapolarla el resultado favorece la apuesta.

> La calibración se midió sobre picks elegidos, todos por encima del 50%.
> Aplicada por debajo, subía las probabilidades y fabricaba valor en los
> longshots. `calibration.for_betting` solo puede empeorar una apuesta.

### 8. Verificar el formato real, no uno supuesto

Un parser se prueba contra captura real de la fuente. Un ejemplo sintético lo
escribe quien escribe el parser, así que los dos comparten el mismo
malentendido. Ver `tests/datos/`.

### 9. Documentar la aproximación, no esconderla

Toda simplificación se escribe donde se usa, con su tamaño. La matriz de
marcadores se trunca en 16 goles y deja fuera 6.2e-08 de masa: está medido y
con test, en vez de aparecer como misterio la próxima vez.

## Repository vs database
Supabase (`xuebtkafypivqygyqgcv`) is the source of truth for dynamic structured records and the only database that receives writes. Neon (`small-leaf-72827293`) is a read-only archive of data prior to November 2026. GitHub is the source of truth for code, model definitions, tests, durable methodology, small reference datasets, mappings, research notes and archived legacy assets.

Never commit secrets or credentials. Never use certainty language.

## Rival en props de jugador
Ninguna proyeccion de jugador se recomienda sin el rival. Usar `sportlab/props.py`, que ajusta por separado puntos, rebotes, asistencias y triples permitidos (`core.team_allowed`); nunca un solo numero de "defensa". Antes de recomendar, revisar tambien el historial del jugador contra ese equipo y decirlo si contradice la jugada: el modulo no lo incluye.

## Todo lo aprendido se mide, se guarda y se usa
Cada detalle nuevo (portero, casa, descanso, rival, red vacia) pasa por el mismo camino: 1) medirlo ajustando con una temporada y probando en otra; 2) si mejora, entra al motor con su prueba; si empeora, NO entra y se anota igual; 3) una fila en `public.learning_log`; 4) actualizar la constante cuando haya mas partidos. Un detalle que suena logico pero empeora la prueba queda fuera.

Medido el 28-dic-2026 en NHL (1,595 partidos): el portero abridor mejora; la red vacia y el empate tardio corrigen los handicaps; separar el promedio de casa y de visita empeora y la ventaja de local es casi cero (ganan 52 % y 50 %).

## El modelo se examina solo
`sportlab/evolve.py` corre lunes y jueves (`mejora.yml`): prueba valores vecinos de cada parametro sobre cuatro temporadas y acepta como maximo un cambio por deporte, solo si mejora en 99 % de los remuestreos, en la mayoria de las temporadas y sin empeorar la actual. La version vigente vive en la rama `modelo` con todo su historial; `sportlab/calibration.json` es el punto de partida. No editar parametros a mano ni bajar las puertas para que un cambio entre. Las ideas nuevas (un dato que hoy no se usa) se miden igual antes de programarlas.
