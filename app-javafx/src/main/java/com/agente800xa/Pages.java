package com.agente800xa;

import static com.agente800xa.Json.*;
import static com.agente800xa.Ui.*;

import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.function.Consumer;

import javafx.geometry.Insets;
import javafx.scene.Node;
import javafx.scene.chart.NumberAxis;
import javafx.scene.chart.PieChart;
import javafx.scene.chart.ScatterChart;
import javafx.scene.chart.XYChart;
import javafx.scene.control.Label;
import javafx.scene.control.Tooltip;
import javafx.scene.layout.GridPane;
import javafx.scene.layout.HBox;
import javafx.scene.layout.Priority;
import javafx.scene.layout.VBox;

/** As 5 páginas da aplicação. Cada uma recebe o JSON do cliente e devolve o conteúdo. */
public final class Pages {
    private Pages() {}

    private static VBox page(Map<String, Object> p, String subtitle) {
        VBox v = new VBox(14);
        v.setPadding(new Insets(20, 24, 32, 24));
        v.getStyleClass().add("page");
        v.getChildren().addAll(h1(str(p, "title")), muted(subtitle), headline(str(p, "headline")));
        return v;
    }

    private static Node twoCols(Node a, Node b) {
        GridPane g = new GridPane();
        g.setHgap(14);
        g.add(a, 0, 0);
        g.add(b, 1, 0);
        javafx.scene.layout.ColumnConstraints c = new javafx.scene.layout.ColumnConstraints();
        c.setPercentWidth(50);
        c.setHgrow(Priority.ALWAYS);
        g.getColumnConstraints().addAll(c, c);
        return g;
    }

    private static void insights(VBox v, List<Map<String, Object>> groups, Consumer<String> nav, String empty) {
        if (groups.isEmpty()) { v.getChildren().add(card(muted(empty))); return; }
        for (Map<String, Object> g : groups) v.getChildren().add(insightCard(g, nav));
    }

    // ================= 1. VISÃO GERAL =================
    public static Node overview(Map<String, Object> a, Consumer<String> nav) {
        Map<String, Object> p = obj(a, "pages", "visao_geral");
        Map<String, Object> s = obj(a, "summary");
        VBox v = page(p, "Panorama do cliente. As prioridades e o plano de ação ficam no Roadmap de ações.");
        v.getChildren().add(aiSummary(obj(a, "genai")));
        double hi = num(s, "health_index");
        v.getChildren().add(tiles(
                tile(fmt(hi, 1) + "/100", "Índice de saúde (verificações aprovadas, ponderadas)", hi >= 90 ? "baixa" : hi >= 75 ? "média" : "crítica"),
                tile(str(s, "computers") + " + " + str(s, "controllers"), "Computadores + controladores AC 800M analisados", "baixa"),
                tile(str(s, "priority_groups"), "Causas com prioridade crítica ou alta (de " + str(s, "groups") + ")", "alta"),
                tile(str(s, "critical_assets"), "Ativos que concentram problemas (nível crítico/alto)", "crítica"),
                tile(str(s, "obsolete_assets"), "Equipamentos para modernizar ou fora do homologado", "média"),
                tile(str(s, "hidden_risk_assets"), "Computadores com risco previsto acima do atual (modelo)", "média")));
        Map<String, Object> ctx = obj(a, "context");
        if (!ctx.isEmpty()) {
            Map<String, Object> nodes = obj(ctx, "nodes");
            v.getChildren().add(muted("Contexto (relatório Word): " + str(obj(ctx, "company"), "Name of Plant") + " · "
                    + str(nodes, "Analyzed nodes") + " de " + str(nodes, "Number of nodes") + " nós analisados · relatório de "
                    + str(obj(ctx, "report"), "Report Date")));
        } else {
            v.getChildren().add(muted("Sem relatório Word desta coleta: envie o Word para incluir o contexto e as recomendações da ABB."));
        }
        v.getChildren().add(predictiveBox(obj(a, "predictive"), nav));
        v.getChildren().add(trendBox(obj(a, "trend")));
        if (!str(p, "concentration").isEmpty()) v.getChildren().add(text(str(p, "concentration")));

        javafx.scene.control.Button toRoadmap = new javafx.scene.control.Button("Ver prioridades e plano no Roadmap de ações →");
        toRoadmap.getStyleClass().add("primary");
        toRoadmap.setOnAction(e -> nav.accept("roadmap"));
        v.getChildren().add(toRoadmap);

        List<Map<String, Object>> themes = maps(p, "themes");
        List<String> tc = new ArrayList<>(); List<Double> tv = new ArrayList<>();
        for (Map<String, Object> t : themes) if (num(t, "score") > 0) { tc.add(str(t, "theme")); tv.add(num(t, "score")); }
        List<Map<String, Object>> top = maps(p, "top_assets");
        List<String> ac = new ArrayList<>(); List<Double> av = new ArrayList<>();
        for (Map<String, Object> t : top.subList(0, Math.min(10, top.size()))) { ac.add(str(t, "name")); av.add(num(t, "score")); }
        v.getChildren().add(h2("Onde estão os problemas"));
        v.getChildren().add(twoCols(
                card(hbar("Pontuação de risco por tema", tc, tv, "pontos (gravidade × alcance)", "bar-primary")),
                card(hbar("Ativos que concentram mais problemas", ac, av, "pontos", "bar-secondary"))));

        List<Map<String, Object>> causes = maps(p, "common_causes");
        if (!causes.isEmpty()) {
            v.getChildren().add(h2("Causas comuns encontradas pelo agente"));
            v.getChildren().add(muted("KPIs diferentes que falham exatamente nas mesmas máquinas: resolver a causa resolve todos."));
            for (Map<String, Object> c : causes) v.getChildren().add(causeCard(c));
        }
        v.getChildren().add(modelBox(obj(a, "model")));
        return v;
    }

    static Node aiSummary(Map<String, Object> g) {
        if (!bool(g, "available")) {
            VBox b = card(muted("IA generativa: " + str(g, "reason")));
            b.getStyleClass().add("ai-off");
            return b;
        }
        HBox head = new HBox(10, h2("Resumo da IA"), aiChip(""));
        head.setAlignment(javafx.geometry.Pos.CENTER_LEFT);
        VBox b = card(head, text(str(g, "summary")));
        for (Object d : list(g, "highlights")) b.getChildren().add(text("• " + d));
        Map<String, Object> u = obj(g, "usage");
        if (!u.isEmpty())
            b.getChildren().add(muted("Custo desta análise: US$ " + fmt(num(u, "cost_usd"), 4) + " · "
                    + str(u, "input_tokens") + " tokens de entrada e " + str(u, "output_tokens") + " de saída · "
                    + str(g, "api_calls") + " chamada(s) à API em " + str(g, "seconds") + " s (reanalisar sem mudanças usa o cache e custa zero)"));
        b.getChildren().add(muted("Modelo " + str(g, "model") + (str(g, "effort").isEmpty() ? "" : " (esforço " + str(g, "effort") + ")")
                + " · " + str(g, "causes_written") + " causas com texto individual"
                + (num(g, "lessons_used") > 0 ? " · usou aprendizados de " + str(g, "lessons_used") + " causa(s)" : "")));
        b.getStyleClass().add("ai-card");
        return b;
    }

    static Node predictiveBox(Map<String, Object> p, Consumer<String> nav) {
        VBox b = card(h2("Análise preditiva"), text(str(p, "text")));
        List<Map<String, Object>> top = maps(p, "top_risk");
        if (!top.isEmpty()) {
            List<String> names = new ArrayList<>();
            for (Map<String, Object> r : top) names.add(str(r, "name") + " (" + fmt(num(r, "risk_pred"), 1) + ")");
            b.getChildren().add(muted("Maior risco previsto: " + String.join(", ", names)));
        }
        if (nav != null) {
            javafx.scene.control.Button go = new javafx.scene.control.Button("Ver roadmap de ações →");
            go.getStyleClass().add("link-button");
            go.setOnAction(e -> nav.accept("roadmap"));
            b.getChildren().add(go);
        }
        b.getStyleClass().add("cause");
        return b;
    }

    static VBox causeCard(Map<String, Object> c) {
        VBox b = card(text(str(c, "text")),
                muted("Temas: " + String.join(", ", list(c, "themes").stream().map(String::valueOf).toList())
                        + "   ·   Grupos: " + String.join(", ", list(c, "groups").stream().map(String::valueOf).toList())));
        javafx.scene.control.TitledPane tp = new javafx.scene.control.TitledPane("Detalhes técnicos",
                new VBox(6, muted("KPIs: " + String.join(" · ", list(c, "kpis").stream().map(String::valueOf).toList())),
                        muted("Ativos: " + String.join(", ", list(c, "assets").stream().map(String::valueOf).toList()))));
        ((Label) ((VBox) tp.getContent()).getChildren().get(0)).setWrapText(true);
        ((Label) ((VBox) tp.getContent()).getChildren().get(1)).setWrapText(true);
        tp.setExpanded(false);
        tp.getStyleClass().add("details");
        b.getChildren().add(tp);
        b.getStyleClass().add("cause");
        return b;
    }

    static Node trendBox(Map<String, Object> t) {
        if (!bool(t, "available")) {
            return card(new Label("Tendência"), muted(str(t, "reason")));
        }
        String dir = str(t, "direction");
        String lvl = dir.equals("piora") ? "crítica" : dir.equals("melhora") ? "baixa" : "média";
        VBox b = card(h2("Tendência desde " + str(t, "previous")),
                tiles(tile((num(t, "health_delta") > 0 ? "+" : "") + fmt(num(t, "health_delta"), 1), "Variação do índice de saúde (" + dir + ")", lvl),
                        tile(str(t, "new_count"), "Problemas novos", "alta"),
                        tile(str(t, "resolved_count"), "Problemas resolvidos", "baixa"),
                        tile(String.valueOf(list(t, "recurring").size()), "Recorrentes (em coletas seguidas)", "média")));
        List<String> lines = new ArrayList<>();
        for (Map<String, Object> g : maps(t, "new_by_group")) lines.add("novo: " + str(g, "title") + " (" + str(g, "count") + ")");
        for (Map<String, Object> g : maps(t, "resolved_by_group")) lines.add("resolvido: " + str(g, "title") + " (" + str(g, "count") + ")");
        if (!lines.isEmpty()) b.getChildren().add(muted(String.join("   ·   ", lines.subList(0, Math.min(8, lines.size())))));
        return b;
    }

    static Node modelBox(Map<String, Object> m) {
        if (!bool(m, "available")) return card(new Label("Modelo preditivo"), muted(str(m, "reason")));
        return card(new Label("Modelo preditivo de risco (rede neural)"),
                muted(str(m, "type") + ", treinado com " + str(m, "n_samples") + " computadores de " + list(m, "clients").size()
                        + " cliente(s). Erro médio na validação cruzada: " + fmt(num(m, "cv_mae"), 2) + " pontos de score (prever a média erraria "
                        + fmt(num(m, "baseline_mae"), 2) + "). Variáveis que o modelo usa: "
                        + String.join(", ", list(m, "selected_labels").stream().map(String::valueOf).toList()) + "."));
    }

    // ================= 2. SAÚDE =================
    public static Node health(Map<String, Object> a, Consumer<String> nav) {
        Map<String, Object> p = obj(a, "pages", "saude");
        VBox v = page(p, "Recursos, sistema operacional, rede, 800xA e controladores.");
        List<String> c = new ArrayList<>(); List<Double> h = new ArrayList<>();
        for (Map<String, Object> t : maps(p, "themes")) { c.add(str(t, "theme")); h.add(num(t, "health")); }
        v.getChildren().add(card(hbar("Saúde por tema (100 = tudo aprovado)", c, h, "%", "bar-ok")));
        v.getChildren().add(h2("O que precisa de atenção"));
        insights(v, maps(p, "groups"), null, "Nenhum problema de saúde.");
        v.getChildren().add(h2("Computadores"));
        v.getChildren().add(muted("Risco previsto = score de saúde que a rede neural espera para a máquina; acima do atual sugere problema se formando."));
        v.getChildren().add(table(maps(p, "computers"), 12,
                col("Computador", "name", 170), col("Papel", "role", 200), numCol("CPU %", "cpu", 65, 1), numCol("RAM %", "ram", 65, 1),
                numCol("Disco C: %", "disk", 80, 1), numCol("Eventos de erro no log", "log_events", 140),
                numCol("Score atual", "score_now", 85), numCol("Risco previsto", "risk_pred", 100, 1), levelCol("Nível", "risk_level", 110)));
        List<Map<String, Object>> ctrl = maps(p, "controllers");
        if (!ctrl.isEmpty()) {
            v.getChildren().add(h2("Controladores AC 800M"));
            v.getChildren().add(table(ctrl, 10, col("Controlador", "name", 140), col("Modelo", "type", 90),
                    numCol("Carga CPU %", "cpu", 95, 1), numCol("Carga cíclica %", "cyclic", 110, 1), numCol("Heap %", "heap", 75, 1),
                    col("Qualidade do tempo", "time_quality", 120), col("Upgrade pendente", "upgrade_due", 120)));
        }
        return v;
    }

    // ================= 3. RISCOS =================
    public static Node risks(Map<String, Object> a, Consumer<String> nav) {
        Map<String, Object> p = obj(a, "pages", "riscos");
        VBox v = page(p, "Segurança cibernética e pontos que podem parar a operação (licenças, backup, redundância, tempo, domínio).");
        List<String> c = new ArrayList<>(); List<Double> n = new ArrayList<>();
        for (Map<String, Object> s : maps(p, "security_breakdown")) { c.add(str(s, "group")); n.add(num(s, "assets")); }
        List<Map<String, Object>> exp = maps(p, "exposed_assets");
        List<String> ec = new ArrayList<>(); List<Double> en = new ArrayList<>();
        for (Map<String, Object> e : exp.subList(0, Math.min(10, exp.size()))) { ec.add(str(e, "name")); en.add(num(e, "security_errors")); }
        if (!c.isEmpty())
            v.getChildren().add(twoCols(card(hbar("Computadores afetados por tipo de falha de segurança", c, n, "computadores", "bar-critical")),
                    card(hbar("Ativos mais expostos (nº de regras de segurança em erro)", ec, en, "regras", "bar-secondary"))));
        List<Map<String, Object>> causes = maps(p, "common_causes");
        if (!causes.isEmpty()) {
            v.getChildren().add(h2("Causa comum"));
            for (Map<String, Object> cc : causes.subList(0, Math.min(3, causes.size()))) v.getChildren().add(causeCard(cc));
        }
        v.getChildren().add(h2("Riscos encontrados"));
        insights(v, maps(p, "groups"), null, "Nenhum risco operacional.");
        return v;
    }

    // ================= 4. ATUALIZAÇÕES =================
    public static Node updates(Map<String, Object> a, Consumer<String> nav) {
        Map<String, Object> p = obj(a, "pages", "atualizacoes");
        VBox v = page(p, "Patches, versões do Windows e do 800xA, software de terceiros e equipamentos obsoletos.");
        Map<String, Object> cnt = obj(p, "obsolescence_counts");
        PieChart pie = new PieChart();
        for (String k : List.of("crítico", "planejar", "atenção")) {
            double x = num(cnt, k);
            if (!Double.isNaN(x)) pie.getData().add(new PieChart.Data(k + " (" + fmt(x, 0) + ")", x));
        }
        pie.setTitle("Equipamentos por situação de ciclo de vida");
        pie.setLegendVisible(false);
        pie.setAnimated(false);
        pie.setPrefHeight(300);
        for (PieChart.Data d : pie.getData()) {
            String k = d.getName().split(" ")[0];
            d.getNode().setStyle("-fx-pie-color: " + (k.equals("crítico") ? "#c62828" : k.equals("planejar") ? "#e8710a" : "#c99400") + ";");
        }
        List<Map<String, Object>> roll = maps(p, "rollups_by_asset");
        List<String> rc = new ArrayList<>(); List<Double> rv = new ArrayList<>();
        for (Map<String, Object> r : roll.subList(0, Math.min(10, roll.size()))) { rc.add(str(r, "name")); rv.add(num(r, "pending")); }
        v.getChildren().add(twoCols(card(pie), card(hbar("Rollups do 800xA pendentes por computador", rc, rv, "pacotes", "bar-primary"))));
        v.getChildren().add(h2("Plano de atualização"));
        insights(v, maps(p, "groups"), null, "Nenhuma atualização pendente.");
        v.getChildren().add(h2("Equipamentos obsoletos ou fora do homologado"));
        v.getChildren().add(muted("Baseado apenas no que a coleta informa: versão do Windows, fim de suporte, último patch e revisão de hardware dos controladores."));
        v.getChildren().add(table(maps(p, "obsolescence"), 14, col("Ativo", "asset", 120), col("Tipo", "type", 115),
                col("Modelo / versão", "model", 210), levelCol("Situação", "status", 70), col("Fim de suporte", "eol", 85),
                col("Último patch", "last_patch", 85), col("Motivos", "reasons", 470)));
        return v;
    }

    // ================= 5. MANUTENÇÃO =================
    public static Node maintenance(Map<String, Object> a, Consumer<String> nav) {
        Map<String, Object> p = obj(a, "pages", "manutencao");
        VBox v = page(p, "Ações ordenadas por retorno: impacto dividido pelo esforço. “Ganho rápido” = esforço baixo e impacto relevante.");
        List<Map<String, Object>> pts = maps(p, "risk_ranking");
        NumberAxis x = new NumberAxis(); x.setLabel("score atual (problemas de hoje)");
        NumberAxis y = new NumberAxis(); y.setLabel("risco previsto pelo modelo");
        ScatterChart<Number, Number> sc = new ScatterChart<>(x, y);
        sc.setTitle("Risco previsto × situação atual (acima da diagonal = risco se formando)");
        sc.setLegendVisible(false);
        sc.setAnimated(false);
        XYChart.Series<Number, Number> s = new XYChart.Series<>();
        for (Map<String, Object> r : maps(obj(a, "pages", "saude"), "computers")) {
            double rp = num(r, "risk_pred"), sn = num(r, "score_now");
            if (Double.isNaN(rp) || Double.isNaN(sn)) continue;
            XYChart.Data<Number, Number> d = new XYChart.Data<>(sn, rp);
            d.setExtraValue(str(r, "name"));
            s.getData().add(d);
        }
        sc.getData().add(s);
        for (XYChart.Data<Number, Number> d : s.getData())
            Tooltip.install(d.getNode(), new Tooltip(d.getExtraValue() + "\natual " + fmt(d.getXValue().doubleValue(), 0)
                    + " · previsto " + fmt(d.getYValue().doubleValue(), 1)));
        sc.setPrefHeight(320);
        VBox hidden = card(h2("Risco se formando"),
                muted("Máquinas que hoje têm poucos problemas, mas se parecem com as que têm muitos. Boas candidatas a manutenção preventiva."),
                table(maps(p, "hidden_risk"), 8, col("Computador", "name", 150), col("Papel", "role", 200),
                        numCol("Score atual", "score_now", 90), numCol("Risco previsto", "risk_pred", 100, 1), levelCol("Nível", "risk_level", 90)));
        v.getChildren().add(twoCols(card(sc), hidden));
        v.getChildren().add(h2("Oportunidades, da mais vantajosa para a menos"));
        insights(v, maps(p, "opportunities"), null, "Nenhuma oportunidade de manutenção.");
        List<Map<String, Object>> hot = maps(p, "controllers_hot");
        if (!hot.isEmpty()) {
            v.getChildren().add(h2("Controladores com carga alta"));
            v.getChildren().add(table(hot, 8, col("Controlador", "name", 140), col("Modelo", "type", 90), numCol("Carga CPU %", "cpu", 100, 1),
                    numCol("Carga cíclica %", "cyclic", 110, 1), numCol("Heap %", "heap", 80, 1)));
        }
        v.getChildren().add(modelBox(obj(a, "model")));
        return v;
    }

    // ================= 6. ROADMAP =================
    public static Node roadmap(Map<String, Object> a, Consumer<String> nav) {
        Map<String, Object> p = obj(a, "pages", "roadmap");
        VBox v = page(p, "Gerado pelo agente a partir dos insights, do modelo preditivo e do contexto do relatório Word. "
                + "Ordem: urgência e esforço; ações que se repetem entre coletas são antecipadas.");
        List<Map<String, Object>> phases = maps(p, "phases");
        List<javafx.scene.Node> tl = new ArrayList<>();
        String[] lv = {"crítica", "alta", "média", "baixa"};
        int k = 0;
        for (Map<String, Object> ph : phases)
            tl.add(tile(String.valueOf(list(ph, "items").size()), str(ph, "title") + " · " + str(ph, "window"), lv[Math.min(k++, 3)]));
        v.getChildren().add(tiles(tl.toArray(new javafx.scene.Node[0])));
        Map<String, Object> gen = obj(a, "genai");
        if (bool(gen, "available") && !str(gen, "roadmap_intro").isEmpty()) {
            HBox hh = new HBox(10, text(str(gen, "roadmap_intro")), aiChip(""));
            hh.setAlignment(javafx.geometry.Pos.CENTER_LEFT);
            v.getChildren().add(card(hh));
        }
        if (!bool(p, "has_context"))
            v.getChildren().add(muted("Sem o relatório Word desta coleta: o roadmap usa só o playbook do agente. Envie o Word para incluir as recomendações da ABB."));
        for (Map<String, Object> ph : phases) {
            List<Map<String, Object>> items = maps(ph, "items");
            if (items.isEmpty()) continue;
            Label h = h2(str(ph, "title") + " — " + str(ph, "window"));
            h.getStyleClass().add("phase-" + str(ph, "key"));
            v.getChildren().add(h);
            for (Map<String, Object> it : items) v.getChildren().add(roadmapCard(it));
        }
        return v;
    }

    static VBox roadmapCard(Map<String, Object> it) {
        String level = str(it, "level");
        HBox head = new HBox(10);
        head.setAlignment(javafx.geometry.Pos.CENTER_LEFT);
        Label n = new Label(str(it, "order"));
        n.getStyleClass().add("rank");
        Label t = new Label(str(it, "title"));
        t.getStyleClass().add("card-title");
        t.setWrapText(true);
        HBox.setHgrow(t, Priority.ALWAYS);
        head.getChildren().addAll(n, badge(level, level), t);
        if (bool(it, "recurring")) { Label r = new Label("recorrente"); r.getStyleClass().addAll("chip", "chip-warn"); head.getChildren().add(r); }
        Map<String, Object> ai = obj(it, "ai");
        boolean hasAi = !ai.isEmpty();
        if (hasAi) head.getChildren().add(aiChip(str(ai, "confianca")));
        HBox chips = new HBox(8);
        for (String c : List.of("Responsável: " + str(it, "owner"), "Janela: " + str(it, "window"), "Esforço: " + str(it, "effort"))) {
            Label l = new Label(c);
            l.getStyleClass().add("chip");
            chips.getChildren().add(l);
        }
        VBox box = new VBox(6, head, chips, text(hasAi ? str(ai, "insight") : str(it, "why")));
        String imp = hasAi ? str(ai, "por_que_importa") : str(it, "impact");
        if (!imp.isEmpty()) box.getChildren().add(muted("Por que importa: " + imp));
        if (hasAi && !str(ai, "risco_se_nao_agir").isEmpty()) box.getChildren().add(muted("Se nada for feito: " + str(ai, "risco_se_nao_agir")));
        Label act = new Label("Ação imediata: " + (hasAi ? str(ai, "acao_imediata") : str(it, "action")));
        act.getStyleClass().add("action");
        act.setWrapText(true);
        box.getChildren().add(act);
        VBox how = new VBox(3);
        how.getChildren().add(new Label("Como fazer:"));
        int i = 1;
        List<Object> stepList = hasAi && !list(ai, "como_fazer").isEmpty() ? list(ai, "como_fazer") : list(it, "steps");
        for (Object s : stepList) {
            Label l = new Label(i++ + ". " + s);
            l.setWrapText(true);
            l.getStyleClass().add("body");
            how.getChildren().add(l);
        }
        how.getStyleClass().add("how");
        box.getChildren().add(how);
        if (!str(it, "order_note").isEmpty()) box.getChildren().add(muted("No contexto deste cliente: " + str(it, "order_note")));
        VBox det = new VBox(6);
        List<Object> assets = list(it, "assets");
        if (!assets.isEmpty()) {
            Label al = muted("Ativos (" + assets.size() + "): " + String.join(", ", assets.stream().map(String::valueOf).toList()));
            det.getChildren().add(al);
        }
        List<Map<String, Object>> abb = maps(it, "abb");
        if (!abb.isEmpty()) det.getChildren().add(abbBox(abb));
        if (!det.getChildren().isEmpty()) {
            javafx.scene.control.TitledPane tp = new javafx.scene.control.TitledPane(
                    abb.isEmpty() ? "Ativos" : "Ativos e recomendação da ABB (relatório)", det);
            tp.setExpanded(false);
            tp.getStyleClass().add("details");
            box.getChildren().add(tp);
        }
        if (hasAi) box.getChildren().add(feedbackRow(str(it, "id"), str(ai, "insight")));
        box.getStyleClass().addAll("insight", levelClass(level));
        return box;
    }

    // ================= 7. ARQUIVOS E CONTEXTO =================
    public static Node files(Map<String, Object> a, Object index, Runnable clearAction) {
        VBox v = new VBox(14);
        v.setPadding(new Insets(20, 24, 32, 24));
        v.getChildren().addAll(h1("Arquivos enviados e contexto"),
                muted("Cada envio é guardado na biblioteca por cliente e data da coleta. Nada é sobrescrito: arquivos repetidos são ignorados "
                        + "e versões diferentes com o mesmo nome ganham sufixo _v2, _v3…"));
        v.getChildren().add(table(maps(index, "library"), 12, col("Cliente", "client", 120), col("Data da coleta", "date", 110),
                col("Excel (dados)", "excel_names", 300), col("Word (contexto)", "word_names", 330), col("Situação", "status", 200)));
        javafx.scene.control.Button clear = new javafx.scene.control.Button("Limpar biblioteca…");
        clear.getStyleClass().add("danger");
        clear.setOnAction(e -> clearAction.run());
        v.getChildren().add(clear);
        Map<String, Object> ctx = obj(a, "context");
        v.getChildren().add(h2("Contexto do cliente " + str(a, "client") + " (relatório Word)"));
        if (ctx.isEmpty()) {
            v.getChildren().add(card(muted("Não há relatório Word para a coleta mais recente deste cliente. Envie o arquivo "
                    + "“…Performance_Detailed…docx” da mesma coleta.")));
            return v;
        }
        Map<String, Object> comp = obj(ctx, "company"), rep = obj(ctx, "report"), nodes = obj(ctx, "nodes");
        v.getChildren().add(text("Planta: " + str(comp, "Name of Plant") + "  ·  Empresa: " + str(comp, "Name")
                + "  ·  Local: " + str(comp, "Location") + "  ·  " + str(comp, "SID")
                + "  ·  Coletor: " + str(rep, "Data Collector")));
        v.getChildren().add(tiles(
                tile(str(nodes, "Analyzed nodes") + "/" + str(nodes, "Number of nodes"), "Nós analisados / total", "baixa"),
                tile(str(nodes, "Devices not collected"), "Nós não coletados", "alta"),
                tile(str(nodes, "Devices partially collected"), "Nós coletados parcialmente", "média"),
                tile(str(rep, "Collection Date"), "Data da coleta · relatório de " + str(rep, "Report Date"), "baixa")));
        if (!str(ctx, "summary").isEmpty()) v.getChildren().add(text(str(ctx, "summary")));
        v.getChildren().add(table(maps(ctx, "sections"), 6, col("Seção do relatório", "section", 240),
                numCol("Erros", "errors", 80), numCol("Avisos", "warnings", 80)));
        List<Map<String, Object>> nc = maps(ctx, "not_collected");
        if (!nc.isEmpty()) {
            v.getChildren().add(h2("Nós não coletados"));
            v.getChildren().add(table(nc, 8, col("Nó", "name", 200), col("Tipo", "type", 140), col("Situação", "state", 160)));
        }
        return v;
    }

    public static HBox spacer() { HBox h = new HBox(); HBox.setHgrow(h, Priority.ALWAYS); return h; }

}
