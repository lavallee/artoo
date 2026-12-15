# Which towns have no newspaper

The unit of this analysis is the town, so the map draws towns. Every place and figure here is
invented; the point is the machinery.

::: geo #map base=GEO_BASE data=TOWNS rows=towns
detail=GEO_DETAIL_{group} key=id name=name color=supply outline=states select=group details
tooltip=population:Population,demand:Demand noun=towns fallback=towns-table
zero | No outlet located | chart-1
thin | One outlet | chart-2
held | Held back | chart-5 off
:::

Choose a state, or click inside one, to load its finer boundaries. Shared borders are stored once.

## The same towns as a table

::: grid #towns-table data=TOWNS rows=towns index=id
name | Town | name sub=state
supply | Supply | chip
population | Population | number
demand | Demand | number decimals=1
:::

## The same towns on a scale

::: geo #demand base=GEO_BASE data=TOWNS rows=towns key=id name=name color=demand domain=80,100
outline=states noun=towns tooltip=demand:Demand
:::
