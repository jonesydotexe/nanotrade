/* Verify the exported public artifact using the same parser as the dashboard. */
import {readFileSync, statSync} from "node:fs";
import {parseScan, estimate} from "../ui/scanner.mjs";

const file = process.argv[2];
try {
  if (process.argv.length !== 3 || !file || statSync(file).size > 2_000_000)
    throw Error("Missing or oversized scan file.");
  const scan = parseScan(readFileSync(file, "utf8"));
  const quoted = scan.rows.filter(row => row.ask !== null).length;
  const depth = scan.rows.filter(row => row.depth !== null).length;
  // Run the same exact arithmetic on all rows. These are virtual inputs,
  // not live orders, account information or recommendations.
  for (const row of scan.rows) estimate(row, "0.70", "7", "10");
  if (quoted === 0) throw Error("No valid recorded quotes; live acceptance not met.");
  console.log(JSON.stringify({
    schema: "nanotrade-scan-v1", region: "UK",
    captured: new Date(scan.captured).toISOString(),
    ticker: new Date(scan.ticker).toISOString(),
    rows: scan.rows.length, quoted, depth,
    validation: "dashboard parser and virtual cost calculation passed"
  }));
} catch (error) {
  console.error("Scan artifact rejected:", error.message);
  process.exitCode = 1;
}
