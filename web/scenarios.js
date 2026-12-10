/* Scenario bundle: one preset per slide claim. Same text format as the box under the map.
   claim: thesis claim (T1 never stranded, T2 every fall reached) or known limit (L1-L4) the run evidences;
   role: supports | contrast (a baseline failing shows why the shield is needed) | limit.
   Add or edit freely; house/config indices follow the dropdown order (from 0). */
window.GRIDCLEAR_SCENARIOS = [
`title Probability-1 response
slide Hard tier: almost-sure attractor + switch to reach
claim T2
role supports
house 0
config 0
policy shield_aware
start living 10
random off
seed 1
at 2 fall bedroom
steps 25
expect M1 ok; M2 ok; M3 ok; stranded no; answered>=1; maxsat=1
note The robot starts at the dock inside W. A fall in the bedroom switches it to response mode. It follows the purple SSP path inside R_j, reaches the bedroom and returns to the dock. The panel shows "1 (almost-sure)".`,

`title Door blocked mid-response
slide Random door blocking: almost-sure, not sure
claim T2 L2
role supports
house 0
config 0
policy shield_aware
start living 10
random off
seed 2
at 1 fall study
at 1 block hall_arch 6
steps 35
expect M1 ok; M2 ok; stranded no; answered>=1; maxsat=1
note The hall arch is blocked for 6 steps right as the robot leaves for the study. A blocked attempt costs no battery, so the robot retries (the door turns grey) and goes through once it clears. The study is still reached with probability 1, just later.`,

`title Greedy without shield gets stranded
slide Baseline: greedy, no shield
claim T1
role contrast
house 0
config 0
policy greedy
start kitchen 4
random off
seed 3
at 1 fall bedroom
steps 30
expect M1 bad; stranded yes
note The robot is in the kitchen with 4 battery when a fall happens in the bedroom, 4 moves away. Greedy heads straight there without checking battery, arrives empty and is stranded. M1 fails: this is the violation the shield exists to prevent.`,

`title Same state, shielded: recover first
slide Shield: outside W, go back inside first
claim T1 T2
role supports
house 0
config 0
policy shield_aware
start kitchen 4
random off
seed 3
at 12 fall bedroom
steps 40
expect M1 ok; M2 ok; M4 ok; stranded no; answered>=1; inW=yes
note Same start, but shielded. (kitchen, b=4) is outside W, so the robot heads to the dock and recharges (recovery) until it is back inside W. The fall at t=12 is then answered with probability 1.`,

`title W empty: MaxSat fallback
slide Fix 1: MaxSat when W is empty (a blocked attempt costs 1)
claim L1
role limit
house 0
config 2
policy shield_aware
start living 10
random off
seed 4
at 1 fall bedroom
steps 30
expect maxsat<1; inW=no
note With blocked_cost = 1, repeated blocking can drain the battery, so no room keeps a probability-1 guarantee and W is empty. The panel shows the best achievable probability (MaxSat, gamma = 1) instead of 1.`,

`title Recovery gap (known limit)
slide Honest limit: a second fall while recharging
claim L3
role limit
house 0
config 1
policy shield_aware
start living 6
random off
seed 5
at 1 fall bedroom
at recovery fall kitchen
steps 40
expect recovery=yes; maxsat<1
note With B=6, the bedroom response brings the robot back to the dock with battery below W. A second fall in the kitchen during that recharge window has no probability-1 guarantee (MaxSat < 1). This is the open finding in issue #4.`,

`title Tight battery heatmap
slide Fix 2 figure A at B = 6
claim T1
role supports
house 0
config 1
policy shield_aware
start living 6
random on
seed 6
steps 120
expect M1 ok; stranded no
note B=6 shrinks W, and the far rooms need the full 6. Watch the room shading (min battery to be in W) while the robot patrols and serves fetches.`,

`title Held-out ProcTHOR house
slide Held-out: an unseen layout, re-solved
claim T1 T2
role supports
house 1
config 0
policy shield_aware
start dock 10
random off
seed 7
at 2 fall pi
steps 30
expect M1 ok; M2 ok; stranded no; answered>=1
note A ProcTHOR test house never used for tuning. W and the policies are re-solved for this layout. A fall drawn from the prior is answered with probability 1.`,

`title Long random run (risk-aware)
slide Evaluation: random falls + fetches
claim T1 T2
role supports
house 0
config 0
policy shield_aware
start living 10
random on
seed 8
steps 300
expect M1 ok; M2 ok; M4 ok; stranded no
note 300 steps with random falls (p_u), fetch requests (p_r) and door blocking. Change "policy" to greedy and run again to compare.`,

`title Unlikely-room fall (fat tail)
slide Sprint 3: risk-aware vs risk-blind, the tail
claim T2
role supports
house 0
config 0
policy shield_aware
start living 10
random off
seed 9
at 20 fall entry
steps 40
expect M1 ok; M2 ok; stranded no; answered>=1
note The entry has the lowest fall prior, so the risk-aware robot waits far from it (near the bedroom and gym). A fall there is still answered with probability 1, just slower: this is the tail of Fig D. Change "policy" to shield_blind and run again to compare the response time.`,

`title Forced block, blocked try costs battery
slide Limit: a door held shut on purpose is outside the model
claim L4 L1
role limit
house 0
config 2
policy shield_aware
start living 10
random off
seed 11
at 1 fall bedroom
at 2 block bedroom_door 12
steps 30
expect stranded yes; maxsat<1
note An adversary holds the bedroom door shut for 12 steps while the robot waits at it, and every blocked try costs 1 battery (W is empty for this config). The robot runs out of battery at the door. Under the model, 10 blocks in a row have probability 0.2^10 (about 1e-7); a forced block is not random, so it is outside the guarantee. With blocked cost 0 (preset 2) the same block only delays the response.`,
];
