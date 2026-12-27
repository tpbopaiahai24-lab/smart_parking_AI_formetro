"""Minimum-cost bay assignment for a simultaneous batch of arriving vehicles."""


def hungarian(costs):
    n, m = len(costs), len(costs[0]) if costs else 0
    if n > m:
        raise ValueError("There are fewer available bays than arriving vehicles.")
    u, v, p, way = [0.0]*(n+1), [0.0]*(m+1), [0]*(m+1), [0]*(m+1)
    for i in range(1, n+1):
        p[0] = i; j0 = 0; minimum = [float("inf")]*(m+1); used = [False]*(m+1)
        while True:
            used[j0] = True; i0 = p[j0]; delta = float("inf"); j1 = 0
            for j in range(1, m+1):
                if not used[j]:
                    cur = costs[i0-1][j-1] - u[i0] - v[j]
                    if cur < minimum[j]: minimum[j], way[j] = cur, j0
                    if minimum[j] < delta: delta, j1 = minimum[j], j
            for j in range(m+1):
                if used[j]: u[p[j]] += delta; v[j] -= delta
                else: minimum[j] -= delta
            j0 = j1
            if p[j0] == 0: break
        while True:
            j1 = way[j0]; p[j0] = p[j1]; j0 = j1
            if j0 == 0: break
    result = [None]*n
    for j in range(1, m+1):
        if p[j]: result[p[j]-1] = j-1
    return result
