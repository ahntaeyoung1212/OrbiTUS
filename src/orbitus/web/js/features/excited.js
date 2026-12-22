// Feature module `excited` (OrbiTUS 0.3, stage SB part 1): excited states and the UV-vis spectrum.
// Action 「励起状態」 (詳細な計算), job kind `excited`, result key `excited`, tab 「励起状態」
// (second tab row, shown when a result exists).  The page code is in ../excited-panel.js.
import { S } from '../strings.js';
import { registerStrings, registerCss, registerResult, registerTab, registerAction, registerJob } from '../registry.js';
import { initExcited, openExcitedDialog, isRohf } from '../excited-panel.js';
// self-test steps: ./excited-selftest.js, loaded by index.js after this module (guarded)

registerStrings({
  tabExcited: '励起状態',
  actExcited: '励起状態',
  actExcitedDesc: '吸収スペクトル（UV-vis）と，それぞれの励起状態の対称性・選択則・遷移軌道を求めます．',
  excJob: '励起状態の計算',
  excTitle: '励起状態の計算',
  excHelp: '基底状態の SCF のあと，光を吸収してできる励起状態のエネルギーと振動子強度 f を，低い方から指定した数だけ求めます．',
  excN: '状態の数（1–30）',
  excBadN: '状態の数は 1 から 30 の整数にしてください．',
  excSpin: 'スピン',
  excSinglet: '一重項',
  excTriplet: '三重項',
  excStatesUnr: '励起状態（非制限法）',
  excOpenShell: '開殻分子（非制限法）なので，一重項・三重項は選べません．計算される状態はスピンが混ざることがあります．',
  excTda: 'TDA（タム–ダンコフ近似）を使う',
  excWillRun: '実行する方法：{method}（{theory}）で{what}を求めます．',
  excCorrNote: '{theory} が選ばれていますが，励起状態は HF を基準にした {method} で計算します（{theory} の励起状態は扱いません）．',
  excSolventNote: '溶媒：{solvent}（IEF-PCM，非平衡溶媒和）．',
  excEstimate: '見積もり時間：{time}',
  excRun: '計算する',
  excEmpty: '励起状態の結果はまだありません．左の「発展」から「⑥ 励起状態」を実行してください．',
  excMethod: '方法',
  excGround: '基底状態',
  excStates: '状態',
  excCount: '個',
  excSets: '縮退をまとめて {n} 組',
  excTime: '計算時間',
  excAxis: '横軸',
  excUnitNm: '波長 (nm)',
  excUnitEv: 'エネルギー (eV)',
  excSigma: '幅 σ',
  excSpecHint: '縦線：振動子強度 f に比例（高さ = その状態だけのバンドの頂点）．灰色：f = 0 の状態．縦線をクリックすると状態を選びます．',
  excCsvSpecTitle: 'スペクトル（縦線と曲線）を CSV に保存',
  excCsvTableTitle: '状態の表を CSV に保存',
  excXnm: '波長 (nm)',
  excXev: '光子エネルギー (eV)',
  excTopEv: 'エネルギー (eV)',
  excTopNm: '波長 (nm)',
  excY: 'ε (L mol⁻¹ cm⁻¹)',
  excCurveLabel: 'ガウス広がり（σ = {s} eV）',
  excStickLabel: '振動子強度 f',
  excTable: '励起状態の一覧',
  excColState: '状態',
  excColTerm: '記号',
  excColE: 'E (eV)',
  excColNm: 'λ (nm)',
  excColRule: '選択則',
  excColConfig: '主な電子配置',
  excRulesTitle: '選択則（電気双極子遷移）',
  excPg: '点群',
  excXyz: 'x，y，z の既約表現',
  excGroundSym: '基底状態',
  excRuleA: '基底状態 {g} は全対称なので，x，y，z と同じ既約表現 ',
  excRuleB: ' の励起状態だけに吸収が起こります（許容）．',
  excRuleTriplet: '一重項の基底状態から三重項への遷移はスピンが変わるので禁制です（f = 0）．',
  excRuleNone: 'この分子では状態の既約表現を決められないので，選択則は表示しません．f の値を見てください．',
  excRuleZero: '対称性で禁制の状態は，計算でも f = 0 になります．',
  excRuleOpen: '基底状態が {g}（全対称ではない）なので，Γ(基底) ⊗ Γ(励起) が x，y，z のどれかと同じ既約表現になるとき許容です．',
  excRuleOpenList: 'この分子で許容になる励起状態は ',
  excRuleOpenEnd: ' です．',
  excRuleZeroOpen: '対称性で禁制の状態は f = 0 になります．許容の状態でも，α と β の寄与が打ち消し合って f がとても小さくなることがあります．',
  excNto: '遷移軌道',
  excHole: '正孔',
  excParticle: '電子',
  excDensity: '差電子密度',
  excNtoWeight: '主な NTO の重み {w}',
  excNtoSub: '{term}，主な自然遷移軌道（重み {w}）',
  excDensitySub: '励起状態 − 基底状態．正（増える）と負（減る）の等値面',
  excNtoHelp: '正孔：電子が抜ける軌道，電子：電子が入る軌道（自然遷移軌道 NTO）．重みが 100 % に近いほど，一つの軌道間遷移で表せます．',
  excDegNote: '{n} 重に縮退（遷移図は {name}）',
  excBlockRohf: '制限開殻（ROHF / ROKS）では励起状態を計算できません．計算方法を「自動」か「非制限」にしてください．',
});

registerCss('css/excited.css');

registerResult('excited', null);

registerTab({
  id: 'excited', label: S.tabExcited, order: 70, init: initExcited, structureKinds: ['molecule'],
  visible: (st) => !!(st.results && st.results.excited),
});

registerAction({
  id: 'excited', kind: 'excited', section: 'advanced', order: 30, title: S.actExcited, desc: S.actExcitedDesc,
  estimate: true, structureKinds: ['molecule'],
  onClick: () => openExcitedDialog(),
  blockReason: (st) => (isRohf(st.settings) ? S.excBlockRohf : ''),
});

registerJob({
  kind: 'excited', label: S.excJob, resultKey: 'excited', tab: 'excited',
  apply: (res, st) => {
    if (res.scf) {
      st.results.scf = res.scf;
      st.orbital = null;
    }
    st.results.excited = res.excited || null;
  },
});
