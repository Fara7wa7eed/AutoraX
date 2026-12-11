# Data provenance (Lane B and DataCo)

Counted from the files in `data/pack/autorax_data_layer_v1_1/data/` by `source_type` per row.
`assumed cols` = columns whose name ends in `_assumed`.

| File | Rows | Assumed cols | source_type |
|---|---|---|---|
| core/locations_network_nodes | 237 | 0/5 | 112 synthetic_assumption, 100 observed_product_id, 25 observed_label |
| core/network_edges | 377 | 0/8 | all synthetic_assumption |
| core/routes | 377 | 5/11 | all synthetic_assumption |
| core/suppliers | 125 | 2/10 | 100 synthetic_assumption, 25 observed_label |
| core/products | 100 | 3/33 | observed_plus_synthetic_assumptions |
| core/supplier_product_links | 200 | 2/8 | 100 observed_association, 100 synthetic_assumption |
| core/supplier_qualification, supplier_pooled_capacity, product_market_shares | 200 / 125 / 300 | 2 / 2 / 1 | all synthetic_assumption |
| operations/purchase_orders, shipments | 59,366 each | 4 / 3 | synthetic_simulation_output |
| operations/replenishment_requests, inventory_history_daily | 73,000 each | 1 / 1 | synthetic_simulation_output |
| operations/demand_history_daily | 73,000 | 1 | synthetic_assumption |
| operations/disruption_events_synthetic | 2,204 | 4 | synthetic_assumption |
| operations/event_recovery_outcomes | 1,560 | 2 | synthetic_simulation_output |
| recovery/scenario_definitions | 24 | 3 | synthetic_assumption |
| recovery/recovery_strategies (REF + STRAT-00..06) | 8 | 2 | synthetic_assumption |
| recovery/scenario_start_state | 100 | 0 | synthetic_simulation_output |
| recovery/scenario_replication_results | 5,760 | 7 | synthetic_simulation_output |
| source_observed/disruption_observations | 10,000 | 0 | historical, mapped (no source_type column); outcome columns never features |
| real_ml/DataCo_clean_ml_dataset | 180,519 | – | public historical benchmark (licence: needs verification) |

Every Lane B output is labelled `data_mode = simulation`. Lane A and Lane B are never joined at row level.
