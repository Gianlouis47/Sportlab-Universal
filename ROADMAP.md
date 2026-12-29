# SportLab Universal roadmap

Primary sports: MLB, NHL, basketball (NBA/WNBA/NCAAB), American football
(NFL/NCAAF) and soccer. See `docs/primary_sports.md` for field-level scope and
the difference between a baseline and a complete, validated model.

## MLB 2.0

- [x] Season, non-overlapping L10/L20/L30, venue and historical H2H baseline.
- [x] 10,000-draw runs/K simulation; moneyline, totals, team totals and both starters' K lines.
- [x] PA-weighted opposing lineup K% and pitcher K%, with BvP sample shrinkage when supplied.
- [x] Missing-lineup K fallback explicitly noted as a contradiction.
- [ ] Automatic confirmed lineup ingestion, expected PA and workload/pitch-count calibration.
- [ ] Bullpen availability/fatigue and starter/bullpen run prevention.
- [ ] Batter handedness, pitch mix, whiff/CSW and expected contact.
- [ ] Fielding range, speed/baserunning, park and weather inputs with calibrated effects.
- [ ] Market calibration, backtesting and real-provider line/price validation.
- [ ] Explicit provisional/validated statuses and decision gate.

## NHL
- [x] modelo Poisson de goles con factor defensivo vs promedio de liga (`sportlab/sports/nhl/poisson.py`)
- [x] matriz de marcador exacta: 1X2, BTTS, over/under, cobertura de hándicap
- [x] moneyline a dos vías con reparto declarado del empate reglamentario
- [x] totales con push en línea entera, y variante con prórroga
- [ ] goalie confirmation and goalie-vs-opponent
- [ ] xGF/xGA, tiros y ocasiones de alta peligrosidad
- [ ] L5/L10/L20/L30 y desglose local/visita
- [ ] PP/PK
- [ ] rest/B2B/travel/injuries
- [ ] player props

## NBA
- [x] disponibilidad y reparto de minutos por bajas (`sportlab/sports/nba/availability.py`)
- [x] auditoría del método: con roster completo reproduce el PPG real del equipo
- [x] regresión contra resultado real (ORL@ATL 19-dic-2026: proyectado 196.6, real 190, mercado 217.5)
- [ ] redistribución de **uso**, no solo de minutos (los tiros del ausente los toma alguien)
- [ ] factor de ritmo (posesiones), que hoy se asume constante
- [ ] props de jugador con proyección de minutos
- [ ] ajuste defensivo por bajas (hoy solo se ajusta el ataque)

## Enfrentamiento por facetas

Implementado en `sportlab/matchup.py`. Generaliza la formula del libro Poisson
—produccion propia x factor defensivo del rival— de nivel equipo a nivel faceta,
igual para NHL, NBA, NFL y MLB.

- [x] `UnitRate` con partidos y dispersion: una unidad con poca muestra pesa poco
- [x] `resolve_facet`: mide cada duelo en errores estandar, no en diferencia bruta
- [x] Umbral de ruido: una ventaja bajo 2 sigmas no cuenta como ventaja
- [x] Regla del suplente: por debajo de `MIN_GAMES` la faceta devuelve SIN_DATOS
- [x] Puerta de riesgo: sin datos o con hueco grave devuelve SIN PRONOSTICO
- [x] `script()`: el guion se deduce de las facetas, nunca se escribe antes
- [ ] MLB: facetas propias (bullpen, abridor, plato, defensa por posicion)
- [ ] NFL: duelo receptor contra defensor individual
- [ ] Pesos por faceta calibrados contra resultados, hoy todos en 1.0

## Contra quien jugo, y medir sin esperar resultados

- [x] `sportlab/opponent.py` — fuerza de calendario: quita del promedio la
      parte que explica el rival y no el equipo
- [x] Expectativa pitagorica por deporte: detecta al equipo cuyo record no
      sostiene su diferencia de marcador
- [x] Bajas ya absorbidas: una ausencia de mas de 10 partidos YA esta en los
      promedios; restarla otra vez la cuenta dos veces
- [x] `sportlab/clv.py` — valor contra la linea de cierre, la unica medicion
      que converge en decenas de picks
- [x] Migracion aditiva `20261227_closing_line.sql` con vista de CLV
- [ ] Movimiento de linea contra porcentaje del publico (necesita capturar
      apertura y cierre, hoy no hay fuente)
- [ ] Herencia de uso: a quien pasan los tiros del ausente, no solo los minutos
- [ ] Cablear `recent_form.py`, que existe y no se usa
- [ ] ABSORBED_AFTER_GAMES y los pesos de faceta, SIN calibrar

## Dos modos de linea

- [x] `sportlab/lines.py` — linea fija de banca fisica vs alterna de banca online
- [x] El lado lo decide la proyeccion, no el usuario
- [x] `MeasuredError` usa la COTA SUPERIOR del error, no su promedio: la
      inflacion cae con la raiz de las observaciones (1.95x con 3 partidos,
      1.37x con 20, 1.12x con 200), asi que con muestra corta se exige mas
      colchon y la exigencia baja sola. Sin umbrales ni saltos
- [x] `recommend_alternative` da la linea MINIMA que deja el error adentro,
      respetando el salto de escalera de la casa
- [ ] Alimentar MeasuredError desde ledger.picks en vez de pasarlo a mano
- [ ] MIN_CUSHION_RATIO SIN calibrar

## Trayectorias y simulacion visual

- [x] `sportlab/trajectory.py` — el CAMINO del partido, no solo el final:
      posesion por posesion en NBA, gol a gol en NHL
- [x] Verificado contra el motor analitico: los totales coinciden dentro de
      0.6 puntos porcentuales sobre 20.000 corridas
- [x] `build_band` devuelve la BANDA (mediana + percentiles 10-90), no una
      trayectoria elegida. Una sola corrida que cae cerca del resultado real
      es azar; la banda si se puede fallar y por eso vale
- [x] Probabilidad de cubrir la linea en cada minuto
- [x] Interfaz: marcador, reloj, jugada a jugada, grafica de margen con banda
      y distribucion del margen final
- [ ] NFL: trayectoria por drives
- [ ] Alimentar la interfaz desde el motor en vivo, no desde JSON generado
- [ ] Simulacion correlacionada para SGP y props

## Calibracion (28-dic-2026)

Medido sobre los 15 picks del 27-dic: 7 aciertos contra 10.39 esperados, con
sobreconfianza en los tres tramos. Corregido con valores de investigacion.

- [x] `sportlab/calibration.py` — encogimiento logit de un parametro
- [x] MARGIN_SD 12.5 -> 13.5 y TOTAL_SD 17.0 -> 18.5 (iban BAJOS, no altos:
      el mercado de cierre ya yerra 13.2 y 18.0, y un modelo propio no puede
      errar menos que el mercado)
- [x] SHRINKAGE_GAMES 20 -> 171, desde la fiabilidad 0.09 medida por
      Jones (2008) para el split local/visita de una temporada
- [ ] Reestimar `a` con mas de 300 partidos, sobre TODOS los pronosticos y no
      solo sobre los picks (calibrar solo con picks sesga: son justo los casos
      donde el modelo mas se aparta del mercado)
- [ ] NHL: goles a puerta vacia (0.39/partido) y prorroga/shootout (20-27%),
      que rompen el Poisson simple en el final del partido
- [ ] NBA: separar ritmo de eficiencia en vez de multiplicar promedios

## Mantenimiento: resultados con nombre (28-dic-2026)

Un desempacado al reves de una tupla de tres floats produjo un umbral de
rentabilidad del 23% en vez del 55%, sin excepcion y con numeros verosimiles.
Se detecto solo porque una probabilidad dio 0.0%, que es imposible.

- [x] Las 11 funciones publicas que devolvian tuplas desnudas ahora devuelven
      NamedTuple: el cambio es compatible, el codigo viejo sigue funcionando
- [x] `total_goals_probabilities` -> TotalProbabilities(over, under, push)
- [x] `margin_cover` -> MarginCover(home_covers, away_covers)
- [x] `two_way_moneyline` -> TwoWayMoneyline(home, away)
- [x] `no_vig_probabilities` -> NoVigProbabilities(side_a, side_b)
- [x] `win_probabilities` -> WinProbabilities(away, home), la UNICA del motor
      con el visitante primero, ahora documentado en el propio tipo
- [x] `recent_blend`, `project_team`, `project_expected_runs` tambien
- [x] 16 tests que fijan nombres y orden: reordenar campos rompe la prueba en
      vez de romper el resultado en silencio
- [x] Identidad over+under+push=1 como guarda independiente del nombre

## Auditoria de fallo silencioso (28-dic-2026)

Despues del bug de la tupla se audito el codigo con ruff buscando la misma
clase de defecto: el que no lanza excepcion y devuelve un numero verosimil.

- [x] `Band` tenia SEIS series paralelas sin garantia de medir igual, y
      `cover_at` las recorria con un zip sin `strict`: un desajuste recortaba
      por la lista corta y devolvia la probabilidad de otro minuto, sin aviso.
      Invariante en `__post_init__` (el momento donde estaria el defecto real)
      mas `strict=True` como defensa en profundidad
- [x] Comprobado que `Band` es `frozen`: el invariante no caduca, porque por
      la via normal ninguna serie se puede desalinear despues
- [x] `MatchupReport` tiene dos listas pero NO son paralelas (facetas y
      riesgos son cosas distintas): revisado y sin cambios
- [x] `test_un_informe_vacio_no_promedia` pasaba una mutacion: sin la guarda,
      `mean([])` lanza StatisticsError, que hereda de ValueError, asi que un
      `pytest.raises(ValueError)` a secas no distinguia nada. Ahora comprueba
      el mensaje y caza la regresion
- [x] 11 tests mas (294 en total), seis de ellos uno por serie de la banda

Lo cosmetico de ruff (120 lineas largas, 63 mensajes de excepcion) se deja: no
es deuda tecnica, es ruido, y tocarlo no aporta valor.

## Bajas NBA: reparto de uso (28-dic-2026)

El modulo estaba marcado como roto y lo estaba por dos razones distintas.

- [x] El exponente 0.90 REDUCIA la produccion por minuto al subir los minutos,
      cuando en una baja el efecto va al reves. Es el defecto que subio a
      Houston al 88% contra OKC con cinco titulares fuera; OKC gano por 17 con
      suplentes. Eliminado
- [x] Ese mismo exponente castigaba puntos, rebotes y asistencias por igual.
      El uso apenas toca los rebotes y no cuenta las asistencias: ahora esas dos
      escalan solo con minutos
- [x] Reparto de uso con la identidad contable: lo conservado es uso x minutos
      (USAGE_MINUTES), no la suma de usos del plantel, que no significa nada
- [x] Penalizacion de eficiencia con la pendiente de Falk (2005): -0.6 de
      rating ofensivo por punto de uso, sobre todas las posesiones
- [x] Linea base del uso medida sobre la rotacion ya cuadrada a 240 minutos:
      cuadrar promedios de un plantel de catorce no es asumir carga nueva, y
      castigarlo rompia la calibracion sin bajas
- [x] Dos modos declarados en el resultado (`usage_modeled`): completo con
      usage_pct, solo minutos sin el. Nunca se presenta como ajuste completo lo
      que solo repartio minutos
- [x] 10 tests mas (304 en total)

### Lo que NO se hizo, y por que

- No se estima el uso desde PTS/MIN. Fue mi primer arreglo y era peor que el
  bug: uso ~ PTS/MIN implica la misma eficiencia por posesion para todos, asi
  que repartir posesiones deja de mover el total. Medido: ATL perdia 100
  minutos y 52 puntos de produccion y la proyeccion bajaba 0.6%. Todo el efecto
  de QUIEN juega vive en esa diferencia. Ahora se exige el dato o se declara
  que falta
- La pendiente 0.6 es un promedio. La misma literatura dice que el castigo es
  mayor con uso bajo, que es el caso del suplente que absorbe la baja, asi que
  subestima en el caso que mas importa. Anotado, no corregido: falta la curva
  por tramo
- Sin termino de fatiga por minutos: existe, pero no hay medicion propia

### Pendiente que esto abre

- [ ] Conseguir USG% real por jugador para correr el modo completo. Sin eso el
      sistema corre en solo minutos, que funciona pero no es el metodo
- [ ] Medir la curva uso-eficiencia por tramo en vez del promedio de Falk

## Handicap por lado (28-dic-2026)

Generando los picks del dia salio "EDM +1.5 -> 24.5%", imposible para un +1.5.
Era P(gana Washington por 2+): lados invertidos.

- [x] La causa no fue el descuido sino el hueco de la API: `margin_cover` solo
      contesta "gana el local por N o mas", asi que para saber si el FAVORITO
      cubre +1.5 el que llama tiene que rederivarlo e invertir lados a mano
- [x] `handicap_cover(matrix, home_line)`: el handicap se da SIEMPRE desde el
      local y devuelve los dos lados mas el empuje, ya resueltos
- [x] Test que ata `handicap_cover(m,-1.5).home` con
      `margin_cover(m,2).home_covers`: si una cambia, la otra lo delata
- [x] Test que fija que recibir goles cubre mas que darlos — la desigualdad que
      se da vuelta justo cuando se invierten los lados
- [x] Verificado que la API limpia reproduce al decimal los siete handicaps de
      NHL ya entregados
- [x] 6 tests mas (327 en total)

### Pendiente que esto deja ver

- [ ] Los handicaps entregados no tienen error medido detras: nunca se ha
      calificado un pick de handicap, asi que sus porcentajes salen de la
      distribucion del modelo y no de resultados. Son mas fragiles que los de
      total, y hay que empezar a calificarlos

## La calibracion fabricaba valor en los longshots (28-dic-2026)

Leyendo la escalera real de appuesta.do para EDM@WSH aparecio "mas de 8.5" a
+450 con una ventaja calibrada de +16 puntos. Una ventaja asi sobre una linea
de nueve goles no existe: era mi propia correccion.

- [x] `shrink` es simetrico en logit: acerca al 50% POR LOS DOS LADOS. Corrige
      la sobreconfianza por encima del 50%, pero por debajo SUBE la
      probabilidad — un 5% crudo sale 14.6% calibrado
- [x] La causa: el factor se midio sobre picks ELEGIDOS, todos por encima del
      50%. Ser sobreconfiado en los favoritos no implica ser subconfiado en los
      longshots; eso nunca se midio
- [x] `for_betting()`: minimo entre la cruda y la encogida. La correccion solo
      puede empeorar una apuesta, nunca mejorarla
- [x] 4 tests, uno con el caso exacto que lo delato (331 en total)

### Lo que la casa revelo, y que hay que arreglar

- [ ] La escalera alterna de NHL es TIEMPO REGLAMENTARIO, pero los GF/GA de
      hockey-reference incluyen goles de shootout. Mi lambda sale alta contra
      un mercado de reglamentario, e infla TODOS los "mas" de esa escalera. Hay
      un mercado "incl. prorroga" aparte: es el unico comparable directo. Hay
      que separar los dos en el motor
- [ ] El rango alterno de NBA es estrecho: NOP@TOR va de 215 a 230 sobre una
      linea de 222.5, y el handicap llega como maximo a +5. Las alternativas
      que el modulo `lines` recomienda (mas 208.5, menos 247) NO EXISTEN en la
      plataforma. `recommend_alternative` tiene que conocer el rango real que
      ofrece la casa en vez de proponer lineas imposibles

## Calibracion por frecuencia y motor unificado (28-dic-2026)

- [x] Prueba sin mirar el futuro: 618 partidos de NHL, 478 de NBA, 783 de NFL
- [x] Encogimiento hacia la liga: 15 partidos NBA, 40 NHL, 4 NFL
- [x] `sportlab/projection.py`: bajas obligatorias, descanso, prorroga y mercado
- [ ] Validar por frecuencia el ajuste de bajas (hace falta historico de alineaciones)
- [ ] Bajas de NFL: se revisan pero no se descuentan, falta valor por jugador
- [ ] Altitud: 8 partidos en Denver no alcanzan para medirla; fuera de `projection`
- [ ] Lectura de bajas automatica: hoy se hace con el navegador

## Infraestructura pendiente (bloquea todo lo demás)
- [ ] **Verificador**: registrar cada pick sellado antes del partido, calificarlo
      automáticamente al día siguiente y medir acierto y ROI por deporte, mercado
      y tipo de línea. Sin esto no se puede saber si el motor gana o tuvo suerte.
- [ ] **Ingesta diaria**: calendario, estadísticas, lesiones y líneas, programadas,
      para que el motor trabaje con datos del día y no de un corte manual.
- [ ] **Simulación correlacionada**: cópula sobre las marginales de cada jugador para
      props conjuntos y parlays del mismo partido. Hoy las patas se multiplican como
      si fueran independientes, lo que sobreestima el valor de un SGP.
- [ ] **Calibración por mercado**: medir el sesgo propio del modelo contra el cierre
      del mercado en partidos sin bajas, y corregirlo. Medido una vez (NBA, 19-dic):
      margen -8.3, total +12.9. Una observación no es calibración.

## Next
WNBA/NCAAB, NFL/NCAAF, soccer, tennis, MMA/boxing, volleyball, handball and other sports with sufficient data.

# Pendientes de octubre de 2026 (PR #9)

## NHL, lista original

- [x] Goals for/against deterministic matchup baseline.
- [ ] Confirmed goalie, 5v5 xGF/xGA, shots/high-danger and PP/PK.
- [ ] Rest, roster, lines, travel, 10,000 calibrated goal simulations.
- [ ] ML/regulation, totals, team totals and player/goalie props.

## Basketball

- [x] Points for/allowed baseline and minutes-based points/rebounds/assists/steals means.
- [ ] Pace, possession/efficiency, lineup and injury inputs by league.
- [ ] Correlated minutes/usage and player-stat simulation, price and calibration.

## American football

- [x] Points for/allowed baseline.
- [ ] QB, OL/DL, coverage, EPA, pace, personnel, weather and injuries.
- [ ] NFL/NCAAF calibrated score and player-usage simulations.

## Soccer

- [x] Goals or xG/xGA baseline.
- [ ] Confirmed XI, goalkeeper, league splits, finishing, set pieces and schedule.
- [ ] Calibrated low-scoring and draw model; regulation market settlement.

## Other sports

Tennis has a typed 1–10 offense/defense/serve/return/volley/consistency/recent-form/surface-fit assessment and a side-by-side
comparison table; see `knowledge/tennis/ratings_method.md`. These editorial
ratings do not yield match probabilities or picks. Next: source current
surface-specific serve/return/variation metrics, calibrate against match logs,
then model points, games and sets with backtests and market settlement.
MMA/boxing, volleyball, handball and others follow after the five primary
sports have trustworthy data coverage and backtests.
