import { RadarApp } from "@/components/RadarApp";
import { parseBenchmark } from "@/lib/benchmark";
import { parseCases } from "@/lib/cases";
import benchmark from "@/data/benchmark.json";
import cases from "@/data/cases.json";

export default function Page() {
  return <RadarApp benchmark={parseBenchmark(benchmark)} manifest={parseCases(cases)} />;
}
