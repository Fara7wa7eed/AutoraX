# AutoraX demo transcript

## AutoraX

A delayed shipment is easier to manage before the promised delivery date is missed. AutoraX brings order records, risk scores, shipment updates, and recovery decisions into a logistics control tower. This walkthrough follows the operator and customer journeys using the project's synthetic demonstration data.

## Start with the risk queue

An operator starts by importing orders or opening the risk queue. The deployed late delivery model scored fifty synthetic orders. It classified twenty five as high risk, fifteen as medium risk, and ten as low risk. These are model estimates. The operator can open the record to check the actual shipment evidence.

## Read the shipment record

Here is a real record from the hosted synthetic dataset. Order thirty five had a risk score of zero point eight three two seven three. The operator checks what is recorded, such as the location and checkpoint, before deciding whether the order needs attention. An estimate can change as new shipment evidence arrives.

## Compare recovery options

The Digital Twin lets operators compare a no action baseline with available recovery options. In a hosted benchmark run, AutoraX ranked seven simulated strategies. Splitting supply between suppliers ranked first for that benchmark. These results describe the modeled scenario. A planner still has to check whether its assumptions apply to the shipment.

## Show the source. Record the decision.

An operator can look up the policy before requesting an intervention. For example, the approved synthetic policy says a dispatch supervisor and an authorized reviewer approve expedited shipping. AutoraX shows the supporting source. In a hosted test, an unauthorized approval was rejected, and an authorized reviewer approved a synthetic recommendation.

## Keep customers informed

The customer sees the current stage, latest recorded location, estimated delivery, and shipment history. In the hosted acceptance test, two synthetic customer accounts could each see their own order. Attempts to read the other account's order were denied. The policy assistant also limits references to approved customer sources.

## Built for traceability

The frontend calls a FastAPI backend that stores shipment and decision records in PostgreSQL. Risk scoring and approved policy retrieval run in Python. The verified demo used lexical retrieval to return approved citations. Operational integration workflows are packaged separately, and provider delivery requires its own acceptance evidence.

## Open the public demo

Reviewers can open the public Operator Control Tower and Customer Portal without signing in. Try a shipment, inspect its evidence, and compare the simulation and policy views. The technical report, source code, synthetic datasets, and workflow exports are linked from the AutoraX GitHub README.
