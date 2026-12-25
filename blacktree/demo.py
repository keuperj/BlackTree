"""Create a fresh, editable project with simulated collaboration history."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from .store import Workspace

NAME = 'Demo paper: How long does a moving average remember a pulse?'
METHOD = 'sections/experiment.tex'
MAIN = r'''\documentclass[11pt]{article}
\usepackage[margin=1in]{geometry}
\usepackage{amsmath,tikz,booktabs}
\title{How Long Does a Moving Average Remember a Pulse?}
\author{Mira Vale and Jules Reed (simulated collaborators)}
\date{BlackTree development paper}
\begin{document}
\maketitle
\begin{abstract}
A single bright reading can leave a trace after the source goes dark.
We construct a six-step signal and count how long that trace survives a
three-reading average. All data, collaborators and references in this paper
are fictional fixtures for testing collaborative editing.
\end{abstract}
\input{sections/experiment}
\bibliographystyle{plain}
\bibliography{references}
\end{document}
'''
ROUGH = 'The reading is six at step two and zero all the other times.'
EXPERIMENT = r'''\section{Experiment}
Imagine a lamp observed once per second. The reading is six at step two and zero all the other times.
Following the indexing convention in the sample notebook~\cite{pulse},
let $x_t=6$ for $t=2$ and $x_t=0$ otherwise, including before the first observation.
Our trailing average is
\begin{equation}\label{eq:mean}
 m_t=\frac{x_t+x_{t-1}+x_{t-2}}{3}.
\end{equation}
\input{figures/pulse}
\section{Results}
\begin{center}
\begin{tabular}{lrrrrrr}\toprule
Step $t$ & 0 & 1 & 2 & 3 & 4 & 5 \\ \midrule
Reading $x_t$ & 0 & 0 & 6 & 0 & 0 & 0 \\
Mean $m_t$ & 0 & 0 & 2 & 2 & 2 & 0 \\ \bottomrule
\end{tabular}
\end{center}
'''
FIGURE = r'''\begin{figure}[htbp]\centering
\begin{tikzpicture}[x=1.05cm,y=0.36cm]
\draw[->] (-.45,0)--(5.8,0) node[right] {$t$};
\draw[->] (-.45,0)--(-.45,7) node[above] {reading};
\foreach \t in {0,...,5} \node[below] at (\t,0) {\t};
\foreach \y in {2,4,6} \node[left] at (-.45,\y) {\y};
\draw[thick] (2,0)--(2,6); \fill (2,6) circle (2pt);
\foreach \t in {2,3,4} {\draw[blue,dashed] (\t+.12,0)--(\t+.12,2);
\draw[blue,fill=white] (\t+.12,2) circle (2pt);}
\end{tikzpicture}
\caption{Nonzero samples: the filled dot marks the lamp pulse; open circles
mark the trailing mean. Mean markers are shifted slightly right for legibility.}
\label{fig:pulse}\end{figure}
'''
BIB = '''@misc{pulse,
  author = {Vale, Mira}, title = {Lamp Pulse Test Vectors},
  year = {2024}, note = {Fictional fixture notebook A}
}
@misc{windows,
  author = {Reed, Jules}, title = {Window Boundaries on Paper},
  year = {2025}, note = {Fictional fixture notebook B}
}
'''


def seed(workspace):
    # Build privately, then publish the complete Git repo on the same filesystem.
    with TemporaryDirectory(dir=workspace.root) as staging:
        ws = Workspace(staging)
        mira = dict(kind='human', id='demo-mira', name='Mira (simulated)')
        jules = dict(kind='human', id='demo-jules', name='Jules (simulated)')
        def agent(name, owner):
            return dict(kind='agent', id='demo-'+name.lower(), name=name+' (simulated)', owner=owner['id'])

        pid = ws.create(NAME, mira)
        p = ws.load(pid)

        def edit(file, actor, text, *, old=None, mode=None, pct=None):
            doc = p['files'].get(file, {'text':'', 'revision':0})
            start = doc['text'].index(old) if old else len(doc['text'])
            op = dict(start=start, end=start+len(old or ''), text=text)
            ws.edit(p, dict(file=file, revision=doc['revision'], ops=[op], mode=mode, human_percent=pct), actor)

        def comment(file, actor, text):
            ws.persist(p, dict(action='comment', actor=actor, file=file, text=text, revision=p['files'][file]['revision']))

        edit('main.tex', mira, MAIN, old=p['files']['main.tex']['text'])
        edit(METHOD, mira, EXPERIMENT)
        edit('references.bib', jules, BIB)
        edit('figures/pulse.tex', jules, FIGURE)
        comment(METHOD, jules, 'Tighten the opening sentence, but keep the pulse height and step number unchanged.')
        edit(METHOD, agent('Copyeditor', mira), 'Only step two records any light: six units.', old=ROUGH, mode='polish', pct=90)
        comment(METHOD, mira, 'Results outline: peak falls from 6 to 2; three nonzero means; total stays 6. Explain using the figure and equation.')
        edit(METHOD, agent('ResultsWriter', mira), r'''
Figure~\ref{fig:pulse} shows a peak of two rather than six. The pulse occurs
in three successive windows of Equation~\eqref{eq:mean}; each contributes
two units to the output. The sum is still six, but the last nonzero mean
arrives two steps after the lamp has gone dark.
''', mode='guided', pct=55)
        edit(METHOD, agent('Discussant', jules), r'''
\section{Discussion}
The afterglow belongs to the calculation, not the lamp. An observer who saw
only the averages could mistake one bright flash for three dim ones.
At a recording boundary the distinction matters even for the total: stopping
at step three would discard the last two units~\cite{windows}.
''', mode='free', pct=0)
        comment('figures/pulse.tex', mira, 'Try printing in grayscale: the filled and open markers should still be distinguishable.')
        comment(METHOD, jules, 'For a follow-up, move the pulse to the final step and compare cropped and padded outputs.')
        ws.repo(pid).rename(workspace.repo(pid))
        return pid


if __name__ == '__main__':
    workspace = Workspace(Path(os.getenv('BLACKTREE_HOME', '.blacktree'))/'projects')
    print(f'{NAME}\n{workspace.repo(seed(workspace))}')