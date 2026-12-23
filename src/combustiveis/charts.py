"""Plotly figures that need more than a one-line ``plotly.express`` call."""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go

from .geo import TILE_GRID


def tile_map(df: pd.DataFrame, value: str = "preco_medio", label_fmt: str = "{:.2f}") -> go.Figure:
    """Tile-grid map of Brazil: one square per state coloured by ``value``.

    ``df`` needs a ``uf`` column; states missing from ``df`` are drawn in grey.
    """
    tiles = pd.DataFrame([(uf, c, r) for uf, (c, r) in TILE_GRID.items()], columns=["uf", "col", "row"])
    data = tiles.merge(df, on="uf", how="left")
    has = data[value].notna()
    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=data.loc[~has, "col"],
            y=data.loc[~has, "row"],
            mode="markers+text",
            text=data.loc[~has, "uf"],
            marker=dict(symbol="square", size=52, color="#e5e7eb"),
            hoverinfo="skip",
            showlegend=False,
        )
    )
    fig.add_trace(
        go.Scatter(
            x=data.loc[has, "col"],
            y=data.loc[has, "row"],
            mode="markers+text",
            text=[
                f"<b>{u}</b><br>{label_fmt.format(v)}"
                for u, v in zip(data.loc[has, "uf"], data.loc[has, value], strict=True)
            ],
            textfont=dict(size=11, color="#111827"),
            customdata=data.loc[has, ["uf", value]],
            hovertemplate="%{customdata[0]}: %{customdata[1]:.3f}<extra></extra>",
            marker=dict(
                symbol="square",
                size=52,
                color=data.loc[has, value],
                colorscale="RdYlGn_r",
                colorbar=dict(title="R$", thickness=12),
                line=dict(width=1, color="white"),
            ),
            showlegend=False,
        )
    )
    fig.update_xaxes(visible=False, range=[-0.7, 5.7])
    fig.update_yaxes(visible=False, autorange="reversed", scaleanchor="x", scaleratio=1)
    fig.update_layout(height=520, margin=dict(l=0, r=0, t=10, b=0), plot_bgcolor="rgba(0,0,0,0)")
    return fig
