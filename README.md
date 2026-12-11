# Design and Performance Evaluation of an Enterprise Network

Network, Final Project (Topic 15), ESILV.

Authors: Thomas BOUDRAA, Sabri BEDRAT

This project compares a non-redundant reference architecture with a redundant enterprise network
built in Cisco Packet Tracer (Rapid-PVST+, EtherChannel, HSRP, OSPF multi-area, NAT/PAT and a GRE
tunnel to a branch office). For each experiment we cause a failure and measure the outage seen by
a user PC with a long ping.

## Repository structure

    README.md            this file
    requirements.txt     Python dependency (matplotlib)
    analyze.py           analysis script
    report/              final report (PDF)
    topology/            Packet Tracer files and topology pictures
    configs/             running-config of each device
    results/raw/         raw outputs copied from Packet Tracer
    results/summary.csv  results per experiment and variant (generated)
    results/plots/       charts per experiment (generated)

Packet Tracer files (Cisco Packet Tracer 9.0.1):

    reference.pkt   reference architecture, no redundancy, static routing
    phase2.pkt      second distribution switch, double uplinks, EtherChannel, Rapid-PVST+
    phase3.pkt      HSRP on the distribution switches
    phase4.pkt      second core switch, routed distribution-core links, OSPF multi-area
    phase5.pkt      ISP, branch office, GRE tunnel, NAT/PAT
    final.pkt       final network (phase 5 with the OSPF areas drawn)

Configurations: configs/reference_HOST.txt for the reference architecture and
configs/final_HOST.txt for the final network.

Device passwords: enable secret "class", console and vty "cisco".

## Running the analysis

    pip install -r requirements.txt
    python analyze.py --interval 6

The script reads every file named EXP_VARIANT_runNN.txt in results/raw (for example
E1_pvst_run01.txt), finds the longest series of lost pings and converts it to seconds.
The value 6 is the time cost of one lost ping from a Packet Tracer PC: 10 lost pings to an
address that does not exist took about 60 seconds. The script writes results/summary.csv and
one chart per experiment in results/plots. A run that ends with lost pings is marked as
"not restored", and its outage is only a lower bound.

The script also draws availability curves (results/plots/EXP_curve.png and curves_all.png):
for each variant, the percentage of runs that got a reply at each ping, with all runs aligned
on the failure (ping 0 = first lost ping, or the 11th ping for a run without any loss).

## Reproducing the experiments

1. Open the topology file of the experiment and use Realtime mode.
2. On the PC, start: ping -n 30 TARGET
3. Around the 10th reply, apply the failure command on the device.
4. When the ping is finished, copy the whole output into results/raw/EXP_VARIANT_runNN.txt
5. Undo the failure (no shutdown) and wait for the network to converge before the next run.

E1 - Spanning tree (variants pvst and rpvst)
Topology phase2.pkt. Probe PC10 to 10.1.0.1. Failure: shutdown of ACC1 Gi0/1.
Variant change: spanning-tree mode pvst or spanning-tree mode rapid-pvst.

E5 - Link aggregation (variants single-link and etherchannel)
Topology phase2.pkt. Probe PC20 to 10.1.1.1. Failure: shutdown of DSW-A Fa0/23.
For single-link, Fa0/24 is shut down on both DSW-A and DSW-B before the test.

E2 - HSRP timers (variants hsrp-3-10 and hsrp-1-3)
Topology phase3.pkt. Probe PC10 to 10.1.0.1. Failure: shutdown of DSW-A Fa0/1, Fa0/23 and Fa0/24.
Variant change: standby GROUP timers 1 3 on the VLAN interfaces of both distribution switches.

E3 - Routing (variants static and ospf-10-40)
Topology reference.pkt (static) and phase4.pkt (OSPF). Probe PC10 to 10.0.0.1.
Failure: shutdown of CORE1 Gi0/1.

E4 - OSPF design (variant multi-area)
Topology final.pkt. No ping: compare show ip route on DSW-A, R-EDGE and R-AGENCE.
The outputs are in results/raw/E4_multi-area_HOST.txt.
