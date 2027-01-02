/**
 * mode-resolver.mjs
 *
 * Resolves a Hive mode variable to a { decision, sources } result using the
 * canonical 5-tier precedence chain:
 *
 *   env > root_config > shipped_baseline > skill_override > default
 *
 * (execute mode only: consumer_config sits between root_config and
 * shipped_baseline, see "Execute mode" below.)
 *
 * ## Return shape
 *
 * ```
 * {
 *   decision: string,       // winning mode value (e.g. 'sandcastle', 'multica', 'cc-workflows', 'default')
 *   sources: {              // ONLY the resolving tier key is populated
 *     env?:              string,   // e.g. 'HIVE_EXECUTE_MODE=sandcastle'
 *     root_config?:      string,   // e.g. 'execution.mode=multica'
 *     consumer_config?:  string,   // e.g. 'execution.mode=multica' (execute mode only)
 *     shipped_baseline?: string,   // raw value token
 *     skill_override?:   string,   // raw value token
 *     default?:          string,   // e.g. 'auto'
 *   }
 * }
 * ```
 *
 * ## ctx shape
 *
 * ```
 * {
 *   env?:             string | object, // raw "VARNAME=value" token, or an env object such as process.env
 *   rootConfig?:      object,   // parsed root hive.config.yaml (e.g. { execution: { mode: 'sandcastle' } })
 *   consumerConfig?:  object,   // parsed .pHive/hive.config.yaml (execute mode only)
 *   shippedBaseline?: string,   // additive slot — set by downstream resolver stories; falls through when absent
 *   skillOverride?:   string,   // additive slot — set by skill-local override; falls through when absent
 *   default?:         string,   // caller-supplied default; falls back to 'auto' when absent
 * }
 * ```
 *
 * ## Resolver-name registry
 *
 * The varName argument must be one of the following six recognized strings:
 *   - HIVE_PLAN_MODE
 *   - HIVE_EXECUTION_MODE (old name: HIVE_EXECUTE_MODE, still accepted)
 *   - HIVE_TEST_MODE
 *   - HIVE_DESIGN_MODE
 *   - HIVE_DESIGN_REVIEW_MODE
 *   - HIVE_REVIEW_MODE
 *
 * All six share identical tier semantics. Passing an unrecognized varName is
 * permitted (future-proofing) and falls through to the default tier.
 *
 * ## Env-path silencing rule
 *
 * An env token whose value is not a recognized mode string is silently ignored
 * (reserved for future modes) and resolution falls through to the next tier.
 * Recognized mode strings: sandcastle, multica, cc-workflows, sequential, auto.
 *
 * ## Execute mode
 *
 * The graph runner (hive/lib/dag_executor/run.py) resolves the same setting, so
 * both accept the same names and files:
 *   - HIVE_EXECUTION_MODE is the documented name; HIVE_EXECUTE_MODE is the old
 *     one. Either can be asked for or set. The documented one wins over the other.
 *   - execution.mode is read from the root hive.config.yaml, then from
 *     .pHive/hive.config.yaml (consumerConfig).
 *   - `local` is an explicit "no override": decision 'default', and lower tiers
 *     are not consulted.
 *
 * ## Conflict resolution
 *
 * When env and root_config disagree, env wins per standard Hive precedence.
 * Only the winning tier key is recorded in sources.
 */

/** Recognized mode values — any other env value is silently ignored. */
const RECOGNIZED_MODES = new Set(['sandcastle', 'multica', 'cc-workflows', 'sequential', 'auto']);

/** Names for the execute mode, in precedence order. */
const EXECUTE_MODE_NAMES = ['HIVE_EXECUTION_MODE', 'HIVE_EXECUTE_MODE'];

/** Accept a raw "VARNAME=value" token or an env object; return an env object. */
function envObject(env) {
  if (env == null) return {};
  if (typeof env === 'object') return env;
  const eqIdx = env.indexOf('=');
  return eqIdx === -1 ? {} : { [env.slice(0, eqIdx)]: env.slice(eqIdx + 1) };
}

/**
 * Resolve a Hive mode variable using the 5-tier precedence chain.
 *
 * @param {string} varName - One of the six recognized resolver names (e.g. 'HIVE_EXECUTE_MODE')
 * @param {object} ctx - Resolution context (see module doc-block for shape)
 * @returns {{ decision: string, sources: object }}
 */
export function resolveMode(varName, ctx = {}) {
  const isExecuteMode = EXECUTE_MODE_NAMES.includes(varName);
  const isRecognized = (mode) =>
    RECOGNIZED_MODES.has(mode) || (isExecuteMode && mode === 'local');
  const resolved = (mode, sources) => ({
    decision: isExecuteMode && mode === 'local' ? 'default' : mode,
    sources,
  });

  // Tier 1: env. An unknown value or another variable is silently ignored.
  const env = envObject(ctx.env);
  for (const name of isExecuteMode ? EXECUTE_MODE_NAMES : [varName]) {
    if (isRecognized(env[name])) {
      return resolved(env[name], { env: `${name}=${env[name]}` });
    }
  }

  // Tier 2: root_config, then consumer_config for the execute mode
  const configs = [['root_config', ctx.rootConfig]];
  if (isExecuteMode) configs.push(['consumer_config', ctx.consumerConfig]);
  for (const [tier, config] of configs) {
    const configMode = config?.execution?.mode;
    if (isRecognized(configMode)) {
      return resolved(configMode, { [tier]: `execution.mode=${configMode}` });
    }
  }

  // Tier 3: shipped_baseline
  if (ctx.shippedBaseline != null) {
    return {
      decision: ctx.shippedBaseline,
      sources: { shipped_baseline: ctx.shippedBaseline },
    };
  }

  // Tier 4: skill_override
  if (ctx.skillOverride != null) {
    return {
      decision: ctx.skillOverride,
      sources: { skill_override: ctx.skillOverride },
    };
  }

  // Tier 5: default
  const defaultVal = ctx.default ?? 'auto';
  return { decision: 'default', sources: { default: defaultVal } };
}

export default resolveMode;
