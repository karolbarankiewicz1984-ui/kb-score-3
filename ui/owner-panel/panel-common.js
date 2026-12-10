"use strict";
const leagues = Object.freeze({
  BEL: "Belgia · Pro League",
  ESP: "Hiszpania · La Liga",
  FRA: "Francja · Ligue 1",
  GER: "Niemcy · Bundesliga",
  ITA: "Włochy · Serie A",
  NED: "Holandia · Eredivisie",
  POL: "Polska · Ekstraklasa",
  TUR: "Turcja · Süper Lig",
});
const leagueName = code => Object.hasOwn(leagues, code) ? leagues[code] : code;

function top1Reliability(rows, confidence, correct) {
  const bins = Array.from({length: 10}, () => ({count: 0, confidence: 0, hits: 0}));
  for (const row of rows) {
    const p = confidence(row);
    const bin = bins[Math.min(9, Math.floor(p * 10))];
    bin.count++;
    bin.confidence += p;
    bin.hits += Number(correct(row));
  }
  const populated = bins.filter(bin => bin.count).map(bin => ({
    count: bin.count,
    mean: bin.confidence / bin.count,
    observed: bin.hits / bin.count,
  }));
  return {
    bins: populated,
    ece: rows.length ? populated.reduce(
      (sum, bin) => sum + bin.count * Math.abs(bin.mean - bin.observed) / rows.length, 0
    ) : null,
  };
}
