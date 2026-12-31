import { useCallback, useEffect, useRef, useState } from 'react';
import {
  Award,
  BookOpen,
  Calendar,
  CheckCircle2,
  Disc3,
  Headphones,
  Play,
  RefreshCw,
  Square,
  Trophy,
  XCircle,
} from 'lucide-react';
import { discoveryApi, resolveDiscoveryMediaUrl } from '../../services/discoveryApi';
import type {
  BlindTestCheckResponse,
  BlindTestRound,
  CoverCheckResponse,
  CoverGameRound,
  GameDifficulty,
  GamesSummaryResponse,
  GameType,
  QuizQuestion,
  YearsCheckResponse,
  YearsGameRound,
} from '../../types/discovery';
import { formatDateTime } from '../../utils/format';

interface DiscoveryGamesViewProps {
  onNotify: (tone: 'info' | 'success' | 'warning' | 'error', title: string, detail?: string) => void;
  onError: (msg: string) => void;
}

const GAME_LABELS: Record<GameType, string> = {
  blind_test: 'Blind test local',
  covers: 'Jeu des pochettes',
  years: 'Jeu des années',
  quiz: 'Quiz Culture',
};

const DIFF_LABELS: Record<GameDifficulty, string> = {
  easy: 'Facile',
  medium: 'Moyen',
  hard: 'Difficile',
};

export function DiscoveryGamesView({ onNotify, onError }: DiscoveryGamesViewProps) {
  const [summary, setSummary] = useState<GamesSummaryResponse | null>(null);
  const [activeGame, setActiveGame] = useState<GameType>('blind_test');
  const [difficulty, setDifficulty] = useState<GameDifficulty>('medium');
  const [blindMode, setBlindMode] = useState<'title' | 'artist' | 'album'>('title');
  const [clipSeconds, setClipSeconds] = useState<number>(12);
  const [count, setCount] = useState<number>(5);
  const [loading, setLoading] = useState(false);

  // Common round state
  const [emptyReason, setEmptyReason] = useState<string | null>(null);
  const [roundIdx, setRoundIdx] = useState(0);
  const [score, setScore] = useState(0);
  const [correctCount, setCorrectCount] = useState(0);
  const [finished, setFinished] = useState(false);

  // Blind test
  const [blindRounds, setBlindRounds] = useState<BlindTestRound[]>([]);
  const [blindInput, setBlindInput] = useState('');
  const [blindResult, setBlindResult] = useState<BlindTestCheckResponse | null>(null);
  const [isPlayingClip, setIsPlayingClip] = useState(false);
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const clipTimerRef = useRef<number | null>(null);

  // Cover game
  const [coverRounds, setCoverRounds] = useState<CoverGameRound[]>([]);
  const [coverInput, setCoverInput] = useState('');
  const [coverYearInput, setCoverYearInput] = useState('');
  const [coverResult, setCoverResult] = useState<CoverCheckResponse | null>(null);
  const [coverImgError, setCoverImgError] = useState(false);

  // Years game
  const [yearsRounds, setYearsRounds] = useState<YearsGameRound[]>([]);
  const [yearsInput, setYearsInput] = useState('1980');
  const [yearsResult, setYearsResult] = useState<YearsCheckResponse | null>(null);

  // Culture quiz
  const [quizQuestions, setQuizQuestions] = useState<QuizQuestion[]>([]);
  const [quizPicked, setQuizPicked] = useState<string | null>(null);

  const loadSummary = useCallback(async () => {
    try {
      setSummary(await discoveryApi.getGamesSummary());
    } catch {
      // Non-blocking if backend offline.
    }
  }, []);

  useEffect(() => {
    loadSummary();
  }, [loadSummary]);

  const stopClip = useCallback(() => {
    if (clipTimerRef.current) {
      window.clearTimeout(clipTimerRef.current);
      clipTimerRef.current = null;
    }
    if (audioRef.current) {
      audioRef.current.pause();
    }
    setIsPlayingClip(false);
  }, []);

  useEffect(() => () => stopClip(), [stopClip]);

  const resetRoundState = () => {
    stopClip();
    setEmptyReason(null);
    setRoundIdx(0);
    setScore(0);
    setCorrectCount(0);
    setFinished(false);
    setBlindRounds([]);
    setBlindInput('');
    setBlindResult(null);
    setCoverRounds([]);
    setCoverInput('');
    setCoverYearInput('');
    setCoverResult(null);
    setCoverImgError(false);
    setYearsRounds([]);
    setYearsInput('1980');
    setYearsResult(null);
    setQuizQuestions([]);
    setQuizPicked(null);
  };

  const startGame = async (game: GameType) => {
    setActiveGame(game);
    resetRoundState();
    setLoading(true);
    try {
      if (game === 'blind_test') {
        const res = await discoveryApi.startBlindTest({
          count,
          difficulty,
          clip_seconds: clipSeconds,
          mode: blindMode,
        });
        if (res.empty_reason || res.rounds.length === 0) {
          setEmptyReason(res.empty_reason || 'Aucun morceau disponible pour le blind test.');
        } else {
          setBlindRounds(res.rounds);
        }
      } else if (game === 'covers') {
        const res = await discoveryApi.startCoverGame({ count, difficulty });
        if (res.empty_reason || res.rounds.length === 0) {
          setEmptyReason(res.empty_reason || 'Aucun album disponible pour ce jeu.');
        } else {
          setCoverRounds(res.rounds);
        }
      } else if (game === 'years') {
        const res = await discoveryApi.startYearsGame({ count, difficulty });
        if (res.empty_reason || res.rounds.length === 0) {
          setEmptyReason(res.empty_reason || 'Aucun titre avec année connue.');
        } else {
          setYearsRounds(res.rounds);
        }
      } else {
        const res = await discoveryApi.startQuiz({ count, difficulty });
        if (res.empty_reason || res.questions.length === 0) {
          setEmptyReason(res.empty_reason || 'Importez le catalogue Culture pour lancer le quiz.');
        } else {
          setQuizQuestions(res.questions);
        }
      }
    } catch (err) {
      onError(err instanceof Error ? err.message : 'Impossible de démarrer la partie');
    } finally {
      setLoading(false);
    }
  };

  const finishAndSave = async (finalScore: number, finalCorrect: number, attempts: number) => {
    setFinished(true);
    stopClip();
    const maxPts = attempts * (difficulty === 'easy' ? 10 : difficulty === 'medium' ? 20 : 30);
    try {
      await discoveryApi.saveGameSession({
        game_type: activeGame,
        difficulty,
        score: finalScore,
        max_score: maxPts,
        correct_count: finalCorrect,
        attempts_count: attempts,
      });
      await loadSummary();
      onNotify('success', 'Partie enregistrée', `${finalCorrect}/${attempts} · ${finalScore} pts`);
    } catch {
      // Keep finished screen visible even if save fails.
    }
  };

  const playBlindClip = (round: BlindTestRound) => {
    stopClip();
    const audio = audioRef.current;
    if (!audio) return;
    const src = resolveDiscoveryMediaUrl(round.stream_url);
    if (audio.src !== src) {
      audio.src = src;
    }
    audio.currentTime = round.start_seconds || 0;
    audio
      .play()
      .then(() => {
        setIsPlayingClip(true);
        clipTimerRef.current = window.setTimeout(() => {
          stopClip();
        }, round.clip_seconds * 1000);
      })
      .catch(() => {
        onError('Lecture de l’extrait audio impossible dans ce navigateur.');
      });
  };

  const submitBlind = async (answer: string) => {
    const round = blindRounds[roundIdx];
    if (!round || blindResult) return;
    stopClip();
    try {
      const res = await discoveryApi.checkBlindTest({
        track_id: round.track_id,
        mode: blindMode,
        answer,
        difficulty,
      });
      setBlindResult(res);
      setScore((s) => s + res.points);
      if (res.correct) setCorrectCount((c) => c + 1);
    } catch (err) {
      onError(err instanceof Error ? err.message : 'Vérification impossible');
    }
  };

  const submitCover = async (answer: string) => {
    const round = coverRounds[roundIdx];
    if (!round || coverResult) return;
    try {
      const yearGuess = coverYearInput.trim() ? Number(coverYearInput) : undefined;
      const res = await discoveryApi.checkCover({
        album_id: round.album_id,
        answer,
        year_guess: Number.isFinite(yearGuess) ? yearGuess : undefined,
        difficulty,
      });
      setCoverResult(res);
      setScore((s) => s + res.points);
      if (res.correct) setCorrectCount((c) => c + 1);
    } catch (err) {
      onError(err instanceof Error ? err.message : 'Vérification impossible');
    }
  };

  const submitYear = async (e: React.FormEvent) => {
    e.preventDefault();
    const round = yearsRounds[roundIdx];
    if (!round || yearsResult) return;
    try {
      const res = await discoveryApi.checkYears({
        item_type: round.item_type,
        item_id: round.item_id,
        year_guess: Number(yearsInput),
        difficulty,
      });
      setYearsResult(res);
      setScore((s) => s + res.points);
      if (res.correct) setCorrectCount((c) => c + 1);
    } catch (err) {
      onError(err instanceof Error ? err.message : 'Vérification impossible');
    }
  };

  const pickQuizOption = (option: string) => {
    const q = quizQuestions[roundIdx];
    if (!q || quizPicked !== null) return;
    setQuizPicked(option);
    if (option === q.answer) {
      const pts = difficulty === 'easy' ? 10 : difficulty === 'medium' ? 20 : 30;
      setScore((s) => s + pts);
      setCorrectCount((c) => c + 1);
    }
  };

  const nextRound = (totalRounds: number) => {
    if (roundIdx + 1 >= totalRounds) {
      finishAndSave(score, correctCount, totalRounds);
      return;
    }
    stopClip();
    setRoundIdx((i) => i + 1);
    setBlindInput('');
    setBlindResult(null);
    setCoverInput('');
    setCoverYearInput('');
    setCoverResult(null);
    setCoverImgError(false);
    setYearsResult(null);
    setQuizPicked(null);
  };

  const currentBlind = blindRounds[roundIdx];
  const currentCover = coverRounds[roundIdx];
  const currentYear = yearsRounds[roundIdx];
  const currentQuiz = quizQuestions[roundIdx];

  return (
    <div className="space-y-6">
      {/*
        Exception documentée (décision du 31/12/2026, voir CONTEXT.md §4) : les extraits du
        blind test sont lus ici, dans le navigateur, et non par le lecteur Core, pour ne pas
        remplacer la file d'attente de l'utilisateur. En contrepartie, ce lecteur ne doit
        jamais alimenter l'historique ni les statistiques (garanti par
        tests/test_cross_module_integration.py::test_blind_test_exception_…).
      */}
      <audio ref={audioRef} preload="none" className="hidden" />

      {/* Game selector */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
        {(
          [
            { id: 'blind_test' as GameType, title: 'Blind test local', desc: 'Extraits audio lus localement', icon: Headphones },
            { id: 'covers' as GameType, title: 'Jeu des pochettes', desc: 'Retrouvez l’album et l’année', icon: Disc3 },
            { id: 'years' as GameType, title: 'Jeu des années', desc: 'Devinez l’année de sortie', icon: Calendar },
            { id: 'quiz' as GameType, title: 'Quiz Culture', desc: 'Faits vérifiés Chansonor', icon: BookOpen },
          ] as const
        ).map((g) => {
          const Icon = g.icon;
          const active = activeGame === g.id;
          return (
            <button
              key={g.id}
              type="button"
              onClick={() => {
                setActiveGame(g.id);
                resetRoundState();
              }}
              className={`text-left rounded-xl border p-4 transition-colors space-y-1 ${
                active
                  ? 'border-teal-500 bg-teal-50/70 dark:bg-teal-500/10'
                  : 'border-slate-200 dark:border-slate-800 bg-white dark:bg-[#131720] hover:border-teal-400/50'
              }`}
            >
              <Icon className={`w-5 h-5 ${active ? 'text-teal-600 dark:text-teal-400' : 'text-slate-500'}`} />
              <div className="text-sm font-semibold text-slate-900 dark:text-slate-100">{g.title}</div>
              <div className="text-xs text-slate-500 dark:text-slate-400">{g.desc}</div>
            </button>
          );
        })}
      </div>

      {/* Config bar */}
      <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#131720] p-4 flex flex-wrap items-end gap-3">
        <label className="flex flex-col gap-1 text-xs text-slate-600 dark:text-slate-400">
          Difficulté
          <select
            value={difficulty}
            onChange={(e) => setDifficulty(e.target.value as GameDifficulty)}
            className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 px-3 py-1.5 text-xs text-slate-900 dark:text-slate-100"
          >
            <option value="easy">Facile (10 pts)</option>
            <option value="medium">Moyen (20 pts)</option>
            <option value="hard">Difficile (30 pts)</option>
          </select>
        </label>

        <label className="flex flex-col gap-1 text-xs text-slate-600 dark:text-slate-400 w-24">
          Questions
          <input
            type="number"
            min={3}
            max={15}
            value={count}
            onChange={(e) => setCount(Math.max(3, Math.min(15, Number(e.target.value) || 5)))}
            className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 px-3 py-1.5 text-xs tabular-nums text-slate-900 dark:text-slate-100"
          />
        </label>

        {activeGame === 'blind_test' && (
          <>
            <label className="flex flex-col gap-1 text-xs text-slate-600 dark:text-slate-400">
              Mode
              <select
                value={blindMode}
                onChange={(e) => setBlindMode(e.target.value as 'title' | 'artist' | 'album')}
                className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 px-3 py-1.5 text-xs text-slate-900 dark:text-slate-100"
              >
                <option value="title">Deviner le titre</option>
                <option value="artist">Deviner l’artiste</option>
                <option value="album">Deviner l’album</option>
              </select>
            </label>
            <label className="flex flex-col gap-1 text-xs text-slate-600 dark:text-slate-400 w-24">
              Extrait (s)
              <input
                type="number"
                min={5}
                max={30}
                value={clipSeconds}
                onChange={(e) => setClipSeconds(Math.max(5, Math.min(30, Number(e.target.value) || 12)))}
                className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 px-3 py-1.5 text-xs tabular-nums text-slate-900 dark:text-slate-100"
              />
            </label>
          </>
        )}

        <button
          type="button"
          disabled={loading}
          onClick={() => startGame(activeGame)}
          className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-teal-600 hover:bg-teal-700 disabled:opacity-50 text-white text-xs font-semibold"
        >
          {loading ? <RefreshCw className="w-3.5 h-3.5 animate-spin" /> : <Play className="w-3.5 h-3.5 fill-current" />}
          Nouvelle partie
        </button>
      </div>

      {/* Play area */}
      <section className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#131720] p-6">
        {emptyReason && (
          <div className="py-8 text-center text-sm text-slate-500 dark:text-slate-400">{emptyReason}</div>
        )}

        {finished && (
          <div className="py-8 text-center space-y-3">
            <Trophy className="w-10 h-10 mx-auto text-teal-600 dark:text-teal-400" />
            <h3 className="text-lg font-bold text-slate-900 dark:text-slate-100">
              Partie terminée
            </h3>
            <p className="text-sm text-slate-600 dark:text-slate-400 tabular-nums">
              Score final : <strong>{score} pts</strong> · {correctCount} bonne{correctCount > 1 ? 's' : ''} réponse{correctCount > 1 ? 's' : ''}
            </p>
            <button
              type="button"
              onClick={() => startGame(activeGame)}
              className="px-4 py-2 rounded-lg bg-teal-600 hover:bg-teal-700 text-white text-xs font-semibold"
            >
              Rejouer
            </button>
          </div>
        )}

        {!finished && !emptyReason && activeGame === 'blind_test' && currentBlind && (
          <div className="space-y-5 max-w-2xl">
            <div className="flex items-center justify-between text-xs text-slate-500 tabular-nums">
              <span>Manche {roundIdx + 1} / {blindRounds.length}</span>
              <span>Score : {score} pts</span>
            </div>
            <h3 className="text-base font-semibold text-slate-900 dark:text-slate-100">
              {currentBlind.prompt}
            </h3>
            <div className="flex items-center gap-3">
              <button
                type="button"
                onClick={() => (isPlayingClip ? stopClip() : playBlindClip(currentBlind))}
                className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-teal-600 hover:bg-teal-700 text-white text-xs font-semibold"
              >
                {isPlayingClip ? <Square className="w-3.5 h-3.5 fill-current" /> : <Play className="w-3.5 h-3.5 fill-current" />}
                {isPlayingClip ? 'Arrêter l’extrait' : `Écouter (${currentBlind.clip_seconds} s)`}
              </button>
              <span className="text-xs text-slate-400">
                La réponse reste masquée tant que vous n’avez pas validé.
              </span>
            </div>

            {currentBlind.options.length > 0 && !blindResult && (
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                {currentBlind.options.map((opt) => (
                  <button
                    key={opt}
                    type="button"
                    onClick={() => submitBlind(opt)}
                    className="rounded-xl border border-slate-200 dark:border-slate-700 px-3.5 py-2.5 text-left text-sm text-slate-800 dark:text-slate-200 hover:border-teal-500 hover:bg-teal-50/50 dark:hover:bg-teal-500/10"
                  >
                    {opt}
                  </button>
                ))}
              </div>
            )}

            {!blindResult && (
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  if (blindInput.trim()) submitBlind(blindInput.trim());
                }}
                className="flex gap-2"
              >
                <input
                  type="text"
                  placeholder="Ou saisissez votre réponse…"
                  value={blindInput}
                  onChange={(e) => setBlindInput(e.target.value)}
                  className="flex-1 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 px-3 py-2 text-sm text-slate-900 dark:text-slate-100"
                />
                <button
                  type="submit"
                  className="px-4 py-2 rounded-lg bg-slate-900 dark:bg-slate-100 text-white dark:text-slate-900 text-xs font-semibold"
                >
                  Valider
                </button>
              </form>
            )}

            {blindResult && (
              <div className="rounded-xl border border-slate-200 dark:border-slate-700 p-4 space-y-3">
                <div className="flex items-center gap-2 text-sm font-semibold">
                  {blindResult.correct ? (
                    <CheckCircle2 className="w-5 h-5 text-emerald-500" />
                  ) : (
                    <XCircle className="w-5 h-5 text-rose-500" />
                  )}
                  <span>
                    {blindResult.correct ? `Exact ! +${blindResult.points} pts` : `Réponse attendue : ${blindResult.expected}`}
                  </span>
                </div>
                <p className="text-xs text-slate-500">
                  {blindResult.track.title} — {blindResult.track.artist || 'Artiste inconnu'}
                  {blindResult.track.album ? ` · ${blindResult.track.album}` : ''}
                  {blindResult.track.year ? ` (${blindResult.track.year})` : ''}
                </p>
                <button
                  type="button"
                  onClick={() => nextRound(blindRounds.length)}
                  className="px-4 py-1.5 rounded-lg bg-teal-600 hover:bg-teal-700 text-white text-xs font-semibold"
                >
                  {roundIdx + 1 >= blindRounds.length ? 'Voir le résultat' : 'Manche suivante'}
                </button>
              </div>
            )}
          </div>
        )}

        {!finished && !emptyReason && activeGame === 'covers' && currentCover && (
          <div className="space-y-5 max-w-2xl">
            <div className="flex items-center justify-between text-xs text-slate-500 tabular-nums">
              <span>Manche {roundIdx + 1} / {coverRounds.length}</span>
              <span>Score : {score} pts</span>
            </div>
            <h3 className="text-base font-semibold text-slate-900 dark:text-slate-100">
              {currentCover.prompt}
            </h3>
            <div className="flex flex-wrap gap-5 items-start">
              <div className="w-44 h-44 rounded-xl overflow-hidden border border-slate-200 dark:border-slate-700 bg-slate-100 dark:bg-slate-800 flex items-center justify-center shrink-0">
                {coverImgError ? (
                  <Disc3 className="w-12 h-12 text-slate-400" />
                ) : (
                  <img
                    src={resolveDiscoveryMediaUrl(currentCover.cover_url)}
                    alt="Pochette à deviner"
                    onError={() => setCoverImgError(true)}
                    className="w-full h-full object-cover"
                  />
                )}
              </div>
              <div className="flex-1 min-w-[240px] space-y-3">
                {currentCover.has_year && !coverResult && (
                  <label className="flex flex-col gap-1 text-xs text-slate-500">
                    Bonus année (optionnel, ±1 an : +10 pts)
                    <input
                      type="number"
                      placeholder="ex : 1984"
                      value={coverYearInput}
                      onChange={(e) => setCoverYearInput(e.target.value)}
                      className="w-36 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 px-3 py-1.5 text-sm tabular-nums text-slate-900 dark:text-slate-100"
                    />
                  </label>
                )}
                {!coverResult && currentCover.options.length > 0 && (
                  <div className="grid grid-cols-1 gap-2">
                    {currentCover.options.map((opt) => (
                      <button
                        key={opt}
                        type="button"
                        onClick={() => submitCover(opt)}
                        className="rounded-lg border border-slate-200 dark:border-slate-700 px-3 py-2 text-left text-sm hover:border-teal-500"
                      >
                        {opt}
                      </button>
                    ))}
                  </div>
                )}
                {!coverResult && (
                  <form
                    onSubmit={(e) => {
                      e.preventDefault();
                      if (coverInput.trim()) submitCover(coverInput.trim());
                    }}
                    className="flex gap-2"
                  >
                    <input
                      type="text"
                      placeholder="Nom de l’album…"
                      value={coverInput}
                      onChange={(e) => setCoverInput(e.target.value)}
                      className="flex-1 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 px-3 py-1.5 text-sm text-slate-900 dark:text-slate-100"
                    />
                    <button type="submit" className="px-3 py-1.5 rounded-lg bg-slate-900 dark:bg-slate-100 text-white dark:text-slate-900 text-xs font-semibold">
                      Valider
                    </button>
                  </form>
                )}
              </div>
            </div>

            {coverResult && (
              <div className="rounded-xl border border-slate-200 dark:border-slate-700 p-4 space-y-2">
                <div className="flex items-center gap-2 text-sm font-semibold">
                  {coverResult.correct ? (
                    <CheckCircle2 className="w-5 h-5 text-emerald-500" />
                  ) : (
                    <XCircle className="w-5 h-5 text-rose-500" />
                  )}
                  <span>
                    {coverResult.expected_album} — {coverResult.expected_artist || 'Artiste inconnu'}
                    {coverResult.expected_year ? ` (${coverResult.expected_year})` : ''}
                    {` · +${coverResult.points} pts`}
                  </span>
                </div>
                <button
                  type="button"
                  onClick={() => nextRound(coverRounds.length)}
                  className="px-4 py-1.5 rounded-lg bg-teal-600 hover:bg-teal-700 text-white text-xs font-semibold"
                >
                  {roundIdx + 1 >= coverRounds.length ? 'Voir le résultat' : 'Manche suivante'}
                </button>
              </div>
            )}
          </div>
        )}

        {!finished && !emptyReason && activeGame === 'years' && currentYear && (
          <div className="space-y-4 max-w-xl">
            <div className="flex items-center justify-between text-xs text-slate-500 tabular-nums">
              <span>Manche {roundIdx + 1} / {yearsRounds.length}</span>
              <span>Tolérance : ±{currentYear.tolerance} an{currentYear.tolerance > 1 ? 's' : ''}</span>
            </div>
            <div>
              <h3 className="text-lg font-bold text-slate-900 dark:text-slate-100">
                « {currentYear.title} »
              </h3>
              <p className="text-sm text-slate-500 dark:text-slate-400">{currentYear.artist}</p>
            </div>
            {!yearsResult ? (
              <form onSubmit={submitYear} className="flex items-center gap-3">
                <input
                  type="number"
                  min={1900}
                  max={2035}
                  value={yearsInput}
                  onChange={(e) => setYearsInput(e.target.value)}
                  className="w-32 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 px-3 py-2 text-base font-semibold tabular-nums text-slate-900 dark:text-slate-100"
                />
                <button type="submit" className="px-4 py-2 rounded-lg bg-teal-600 hover:bg-teal-700 text-white text-xs font-semibold">
                  Valider l’année
                </button>
              </form>
            ) : (
              <div className="rounded-xl border border-slate-200 dark:border-slate-700 p-4 space-y-2">
                <div className="flex items-center gap-2 text-sm font-semibold">
                  {yearsResult.correct ? (
                    <CheckCircle2 className="w-5 h-5 text-emerald-500" />
                  ) : (
                    <XCircle className="w-5 h-5 text-rose-500" />
                  )}
                  <span>
                    Année exacte : {yearsResult.expected_year} (écart : {yearsResult.delta} an{yearsResult.delta > 1 ? 's' : ''}) · +{yearsResult.points} pts
                  </span>
                </div>
                <button
                  type="button"
                  onClick={() => nextRound(yearsRounds.length)}
                  className="px-4 py-1.5 rounded-lg bg-teal-600 hover:bg-teal-700 text-white text-xs font-semibold"
                >
                  {roundIdx + 1 >= yearsRounds.length ? 'Voir le résultat' : 'Manche suivante'}
                </button>
              </div>
            )}
          </div>
        )}

        {!finished && !emptyReason && activeGame === 'quiz' && currentQuiz && (
          <div className="space-y-4 max-w-2xl">
            <div className="flex items-center justify-between text-xs text-slate-500 tabular-nums">
              <span>Question {roundIdx + 1} / {quizQuestions.length}</span>
              <span>Score : {score} pts</span>
            </div>
            <h3 className="text-base font-semibold text-slate-900 dark:text-slate-100">
              {currentQuiz.question}
            </h3>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
              {currentQuiz.options.map((opt) => {
                const picked = quizPicked === opt;
                const isAnswer = opt === currentQuiz.answer;
                let cls = 'border-slate-200 dark:border-slate-700 hover:border-teal-500';
                if (quizPicked !== null) {
                  if (isAnswer) cls = 'border-emerald-500 bg-emerald-50 dark:bg-emerald-500/15 text-emerald-800 dark:text-emerald-200';
                  else if (picked) cls = 'border-rose-500 bg-rose-50 dark:bg-rose-500/15 text-rose-800 dark:text-rose-200';
                  else cls = 'border-slate-200 dark:border-slate-800 opacity-60';
                }
                return (
                  <button
                    key={opt}
                    type="button"
                    disabled={quizPicked !== null}
                    onClick={() => pickQuizOption(opt)}
                    className={`rounded-xl border px-3.5 py-2.5 text-left text-sm transition-colors ${cls}`}
                  >
                    {opt}
                  </button>
                );
              })}
            </div>
            {quizPicked !== null && (
              <div className="flex flex-wrap items-center justify-between gap-3 pt-2">
                <span className="text-xs text-slate-500">Source : {currentQuiz.source_note}</span>
                <button
                  type="button"
                  onClick={() => nextRound(quizQuestions.length)}
                  className="px-4 py-1.5 rounded-lg bg-teal-600 hover:bg-teal-700 text-white text-xs font-semibold"
                >
                  {roundIdx + 1 >= quizQuestions.length ? 'Voir le résultat' : 'Question suivante'}
                </button>
              </div>
            )}
          </div>
        )}

        {!finished &&
          !emptyReason &&
          !loading &&
          !currentBlind &&
          !currentCover &&
          !currentYear &&
          !currentQuiz && (
            <div className="py-10 text-center text-sm text-slate-500 dark:text-slate-400">
              Cliquez sur « Nouvelle partie » pour démarrer {GAME_LABELS[activeGame]}.
            </div>
          )}
      </section>

      {/* Subtle progression & goals */}
      {summary && (
        <section className="grid grid-cols-1 lg:grid-cols-12 gap-4">
          <div className="lg:col-span-5 rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#131720] p-4 space-y-3">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2 text-sm font-semibold text-slate-900 dark:text-slate-100">
                <Award className="w-4 h-4 text-teal-600 dark:text-teal-400" />
                Progression
              </div>
              <span className="text-xs font-semibold text-teal-700 dark:text-teal-300 tabular-nums">
                Niveau {summary.level} · {summary.total_score} pts
              </span>
            </div>
            <div className="space-y-2.5">
              {summary.goals.map((goal) => {
                const pct = goal.target_value > 0 ? Math.min(100, (goal.current_value / goal.target_value) * 100) : 0;
                return (
                  <div key={goal.code} className="space-y-1">
                    <div className="flex items-center justify-between text-xs">
                      <span className={`font-medium ${goal.unlocked ? 'text-teal-700 dark:text-teal-300' : 'text-slate-700 dark:text-slate-300'}`}>
                        {goal.title}
                      </span>
                      <span className="text-slate-500 tabular-nums">
                        {goal.current_value} / {goal.target_value}
                      </span>
                    </div>
                    <div className="h-1.5 rounded-full bg-slate-100 dark:bg-slate-800 overflow-hidden">
                      <div className="h-full bg-teal-500" style={{ width: `${pct}%` }} />
                    </div>
                  </div>
                );
              })}
            </div>
          </div>

          <div className="lg:col-span-7 rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#131720] p-4 space-y-3">
            <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
              Historique récent des parties
            </h3>
            {summary.history.length === 0 ? (
              <p className="text-xs text-slate-500 py-4">Aucune partie terminée pour le moment.</p>
            ) : (
              <div className="divide-y divide-slate-100 dark:divide-slate-800/70 text-xs">
                {summary.history.slice(0, 6).map((h) => (
                  <div key={h.id} className="flex items-center justify-between py-2 gap-3">
                    <div className="min-w-0">
                      <span className="font-medium text-slate-800 dark:text-slate-200">
                        {GAME_LABELS[h.game_type] || h.game_type}
                      </span>
                      <span className="ml-2 text-slate-500">{DIFF_LABELS[h.difficulty] || h.difficulty}</span>
                    </div>
                    <span className="text-slate-500 tabular-nums whitespace-nowrap">
                      {h.correct_count}/{h.attempts_count} · {h.score} pts · {formatDateTime(h.completed_at)}
                    </span>
                  </div>
                ))}
              </div>
            )}
          </div>
        </section>
      )}
    </div>
  );
}
