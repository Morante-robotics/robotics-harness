export const meta = {
  name: 'design-loop',
  description: 'One design of a robotics-harness project worked to a stop: r00, blind judge, score, refine rounds, until `rh rounds` says STOP or a product question comes up',
  whenToUse: 'A project design whose spec.json and plan.json have validated (pipeline steps 5-7 of step-coordinator), run unattended, e.g. overnight',
  phases: [
    { title: 'Round', detail: 'cad-designer (r00) or cad-fixer (refine) until the gates pass, then rh rounds round' },
    { title: 'Judge', detail: 'looks-judge with the JUDGE INSTRUCTION line, verbatim' },
    { title: 'Score', detail: 'rh rounds score and status' },
  ],
}

// args: {repo: absolute repo path, ws: 'cad/<design>', brief: the coordinator's brief (<= 15 lines),
//        mesh?: true for a conversion from a mesh (rh rounds init --mesh): r00 is mesh-to-cad, not cad-designer,
//        maxRounds?: hard cap on rounds (default 6), fromRound?: first round number (default 0; a later one
//        resumes: its improvement list is the previous round's score.json)}
// The agents iterate against the checks for hours and people only steer. Engineering is decided by the rules (cad/fits.py, cad/dfm.py, the brief in harness.toml [product], the
// coordinator's defaults); only a question of the owner's four kinds stops the loop, and it goes back to the
// coordinator, who puts it to the owner.
const A = args || {}
if (!A.repo || !A.ws || !A.brief) throw new Error('args: {repo, ws, brief} are required')
const MAX = A.maxRounds || 6

const STEP = {
  type: 'object',
  properties: {
    verdict: { type: 'string', enum: ['PASS', 'FAIL', 'NEEDS_INFO', 'PLAN', 'EXCEPTION_REQUEST'] },
    judge_instruction: { type: 'string', description: 'the JUDGE INSTRUCTION: line exactly as rh rounds printed it, or empty' },
    product_questions: { type: 'array', items: { type: 'string' },
      description: 'only the owner\'s four kinds, each prefixed buy:, looks:, result: or scope:, and only where the brief leaves it open' },
    engineering_decided: { type: 'array', items: { type: 'string' }, description: 'each engineering choice made by the rules, one line' },
    report: { type: 'string', description: '<= 30 lines' },
  },
  required: ['verdict', 'judge_instruction', 'product_questions', 'engineering_decided', 'report'],
}
const SCORE = {
  type: 'object',
  properties: {
    overall: { type: 'number' },
    passed: { type: 'boolean' },
    stop: { type: 'boolean', description: 'true when rh rounds status printed a STOP line' },
    status_line: { type: 'string' },
    improvement: { type: 'array', items: { type: 'string' } },
  },
  required: ['overall', 'passed', 'stop', 'status_line', 'improvement'],
}

const RULES = `Work in ${A.repo} on ${A.ws}. Decide every engineering question yourself by the rules (cad/fits.py, ` +
  `cad/dfm.py, cad/cots/, the brief in harness.toml [product], [owner] when_torn: by default the fewest changes, ` +
  `prints and tests) and list each in engineering_decided. Closing a design phase, the order to print, a split, a ` +
  `fit, a screw, anything on the underside or inside (hidden_faces_free) is engineering. Put in product_questions ` +
  `only what the brief leaves open of the owner's four kinds: buy (money, a part not in hardware.md), looks (visible ` +
  `from a normal viewing angle), result (what only the owner saw), scope (a feature added or dropped, a new scale). ` +
  `Never commit.`

const history = []
let n = A.fromRound || 0
let improvement = []
const rNN = (k) => `r${String(k).padStart(2, '0')}`
const readScore = (k) => agent(
  `In ${A.repo} run \`uv run rh rounds status ${A.ws}\` and read ${A.ws}/rounds/${rNN(k)}/score.json. Report the ` +
  `numbers exactly as printed and the improvement list from that score.json. Change no file.`,
  { label: `${rNN(k)} read score`, phase: 'Score', schema: SCORE, effort: 'low' })

if (n > 0) {
  // Resuming: the refine round n makes the improvement list round n-1 was scored with.
  phase('Score')
  const prev = await readScore(n - 1)
  if (!prev) throw new Error(`could not read ${A.ws}/rounds/${rNN(n - 1)}/score.json: was round ${n - 1} scored?`)
  if (prev.stop) { log(`${rNN(n - 1)} already says STOP: nothing to resume`); return { ws: A.ws, rounds: [] } }
  if (!prev.improvement.length) throw new Error(`${rNN(n - 1)}/score.json has no improvement list to make`)
  improvement = prev.improvement
}
while (n < (A.fromRound || 0) + MAX) {
  phase('Round')
  const first = n === 0
  const step = await agent(
    first
      ? `${A.brief}\n\n${RULES}\nBuild round r00 of ${A.ws}: \`uv run rh rounds check ${A.ws}\` until no FAIL, ` +
        `then \`uv run rh rounds round ${A.ws} 0\`. Return its JUDGE INSTRUCTION line untouched` +
        (A.mesh ? `; a part that cannot meet a rule is an EXCEPTION_REQUEST, its blocks in report.` : `.`)
      : `${RULES}\nRefine round r${String(n).padStart(2, '0')} of ${A.ws}: make exactly this improvement list, gate ` +
        `items first, nothing else:\n- ${improvement.join('\n- ')}\nThen rh rounds check until no FAIL and ` +
        `\`uv run rh rounds round ${A.ws} ${n}\`. Return its JUDGE INSTRUCTION line untouched.`,
    { label: `r${String(n).padStart(2, '0')} ${first ? 'design' : 'refine'}`, phase: 'Round', schema: STEP,
      agentType: first ? (A.mesh ? 'robotics-harness:mesh-to-cad' : 'robotics-harness:cad-designer')
        : 'robotics-harness:cad-fixer' })
  if (!step) { log(`r${n}: the agent died; stopping`); break }
  history.push({ round: n, step })
  if (step.product_questions.length || step.verdict !== 'PASS' || !step.judge_instruction) {
    log(`r${n}: ${step.verdict}, ${step.product_questions.length} product question(s): back to the coordinator`)
    break
  }

  phase('Judge')
  const judged = await agent(step.judge_instruction, { label: `r${n} judge`, phase: 'Judge', agentType: 'robotics-harness:looks-judge' })
  if (!judged) { log(`r${n}: the judge died; stopping`); break }

  phase('Score')
  const score = await agent(
    `In ${A.repo} run \`uv run rh rounds score ${A.ws} ${n}\` and then ` +
    `\`uv run rh rounds status ${A.ws}\`. Report the numbers exactly as printed; the improvement list ` +
    `is the one in ${A.ws}/rounds/r${String(n).padStart(2, '0')}/score.json. Change no file.`,
    { label: `r${n} score`, phase: 'Score', schema: SCORE, effort: 'low' })
  if (!score) { log(`r${n}: scoring failed; stopping`); break }
  history[history.length - 1].score = score
  log(`r${n}: ${score.overall.toFixed(2)} ${score.passed ? 'passed' : 'not passed'} · ${score.status_line}`)
  if (score.stop) break
  improvement = score.improvement
  n += 1
}
if (n >= (A.fromRound || 0) + MAX) log(`stopped at the ${MAX}-round cap, not at a STOP line`)
return { ws: A.ws, rounds: history }
