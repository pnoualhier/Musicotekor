/**
 * @license
 * SPDX-License-Identifier: Apache-2.0
 */

export default function App() {
  return (
    <main className="min-h-screen bg-slate-950 text-slate-100 flex items-center justify-center p-6">
      <section className="max-w-xl w-full rounded-xl border border-slate-800 bg-slate-900/70 p-8 space-y-4">
        <h1 className="text-xl font-semibold tracking-tight">
          Musicothèque — Mission 1
        </h1>
        <p className="text-sm text-slate-300 leading-relaxed">
          Les fondations techniques et le backend Python FastAPI sont prêts dans
          le dossier <code className="px-1.5 py-0.5 rounded bg-slate-800 text-slate-100">Musicotheque/</code>.
        </p>
        <p className="text-sm text-slate-400 leading-relaxed">
          Aucune interface frontend de démonstration ni donnée fictive n&apos;a été
          ajoutée. L&apos;interface utilisateur sera développée lors de la mission 2.
        </p>
      </section>
    </main>
  );
}
