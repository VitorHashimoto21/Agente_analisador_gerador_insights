package com.agente800xa;

import static com.agente800xa.Json.*;

import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.function.Consumer;
import java.util.function.Function;

import javafx.beans.property.SimpleObjectProperty;
import javafx.beans.property.SimpleStringProperty;
import javafx.collections.FXCollections;
import javafx.geometry.Insets;
import javafx.geometry.Pos;
import javafx.scene.Node;
import javafx.scene.chart.BarChart;
import javafx.scene.chart.CategoryAxis;
import javafx.scene.chart.NumberAxis;
import javafx.scene.chart.XYChart;
import javafx.scene.control.Button;
import javafx.scene.control.Label;
import javafx.scene.control.TableCell;
import javafx.scene.control.TableColumn;
import javafx.scene.control.TableView;
import javafx.scene.control.TitledPane;
import javafx.scene.control.Tooltip;
import javafx.scene.layout.FlowPane;
import javafx.scene.layout.HBox;
import javafx.scene.layout.Priority;
import javafx.scene.layout.Region;
import javafx.scene.layout.VBox;

/** Componentes visuais reutilizados pelas páginas. */
public final class Ui {
    private Ui() {}

    static final Locale BR = Locale.forLanguageTag("pt-BR");

    /** Recebe o feedback do usuário: (id da causa, "up"/"down", comentário, texto avaliado). Definido pelo App. */
    public interface Feedback { void send(String cause, String rating, String comment, String text); }
    public static Feedback feedback;

    public static String fmt(double v, int dec) {
        if (Double.isNaN(v)) return "—";
        return String.format(BR, "%,." + dec + "f", v);
    }

    public static String levelClass(String level) {
        return switch (level == null ? "" : level) {
            case "crítica", "crítico", "alto" -> "lvl-critica";
            case "alta", "planejar" -> "lvl-alta";
            case "média", "médio", "atenção" -> "lvl-media";
            default -> "lvl-baixa";
        };
    }

    public static Label badge(String text, String level) {
        Label l = new Label(text.toUpperCase(BR));
        l.getStyleClass().addAll("badge", levelClass(level));
        return l;
    }

    public static Label h1(String t) { Label l = new Label(t); l.getStyleClass().add("h1"); l.setWrapText(true); return l; }
    public static Label h2(String t) { Label l = new Label(t); l.getStyleClass().add("h2"); l.setWrapText(true); return l; }
    public static Label text(String t) { Label l = new Label(t); l.getStyleClass().add("body"); l.setWrapText(true); return l; }
    public static Label muted(String t) { Label l = new Label(t); l.getStyleClass().add("muted"); l.setWrapText(true); return l; }

    public static Label headline(String t) {
        Label l = new Label(t);
        l.getStyleClass().add("headline");
        l.setWrapText(true);
        return l;
    }

    public static VBox card(Node... children) {
        VBox b = new VBox(8, children);
        b.getStyleClass().add("card");
        return b;
    }

    /** Número grande com legenda; level define a cor da faixa lateral. */
    public static VBox tile(String value, String label, String level) {
        Label v = new Label(value);
        v.getStyleClass().add("tile-value");
        Label k = new Label(label);
        k.getStyleClass().add("tile-label");
        k.setWrapText(true);
        VBox b = new VBox(4, v, k);
        b.getStyleClass().addAll("tile", levelClass(level));
        b.setPrefWidth(200);
        b.setMinWidth(170);
        return b;
    }

    public static FlowPane tiles(Node... t) {
        FlowPane f = new FlowPane(12, 12, t);
        f.setPadding(new Insets(4, 0, 4, 0));
        return f;
    }

    /**
     * Cartão de insight: o que acontece (linguagem simples), impacto e o que fazer.
     * Os detalhes técnicos (KPIs, ativos, evidências) ficam escondidos num painel recolhido.
     */
    public static VBox insightCard(Map<String, Object> g, Consumer<String> goToPage) {
        String level = str(g, "level");
        HBox head = new HBox(10);
        head.setAlignment(Pos.CENTER_LEFT);
        String n = str(g, "priority");
        Label num = new Label(n.isEmpty() ? "" : n);
        num.getStyleClass().add("rank");
        num.setManaged(!n.isEmpty());
        num.setVisible(!n.isEmpty());
        Label title = new Label(str(g, "title"));
        title.getStyleClass().add("card-title");
        title.setWrapText(true);
        HBox.setHgrow(title, Priority.ALWAYS);
        head.getChildren().addAll(num, badge(level, level), title);
        if (!str(g, "theme").isEmpty()) {
            Label th = new Label(str(g, "theme"));
            th.getStyleClass().add("chip");
            head.getChildren().add(th);
        }
        if (bool(g, "quick_win")) {
            Label qw = new Label("ganho rápido");
            qw.getStyleClass().addAll("chip", "chip-ok");
            head.getChildren().add(qw);
        }

        Map<String, Object> ai = obj(g, "ai");
        boolean hasAi = !ai.isEmpty();
        if (hasAi) head.getChildren().add(aiChip(str(ai, "confianca")));
        VBox box = new VBox(6, head, text(hasAi ? str(ai, "insight") : str(g, "insight")));
        String impact = hasAi ? str(ai, "por_que_importa") : str(g, "impact");
        if (!impact.isEmpty()) box.getChildren().add(muted("Por que importa: " + impact));
        if (hasAi && !str(ai, "risco_se_nao_agir").isEmpty()) box.getChildren().add(muted("Se nada for feito: " + str(ai, "risco_se_nao_agir")));
        Label act = new Label("O que fazer: " + (hasAi ? str(ai, "acao_imediata") : str(g, "action")));
        act.getStyleClass().add("action");
        act.setWrapText(true);
        box.getChildren().add(act);

        HBox foot = new HBox(10);
        foot.setAlignment(Pos.CENTER_LEFT);
        foot.getChildren().add(muted("Esforço: " + str(g, "effort") + "   ·   " + str(g, "n_kpis") + " verificação(ões)   ·   "
                + (str(g, "scope").equals("sistema") ? str(g, "occurrences") + " ocorrência(s) no sistema"
                : str(g, "affected_assets") + " ativo(s) afetado(s)")));
        String page = str(g, "page");
        if (goToPage != null && !page.isEmpty()) {
            Region sp = new Region();
            HBox.setHgrow(sp, Priority.ALWAYS);
            Button go = new Button("Abrir página →");
            go.getStyleClass().add("link-button");
            go.setOnAction(e -> goToPage.accept(page));
            foot.getChildren().addAll(sp, go);
        }
        box.getChildren().addAll(foot, details(g));
        if (hasAi) box.getChildren().add(feedbackRow(str(g, "id"), str(ai, "insight")));
        box.getStyleClass().addAll("insight", levelClass(level));
        return box;
    }

    public static Label aiChip(String confidence) {
        Label l = new Label("✦ IA generativa" + (confidence == null || confidence.isEmpty() ? "" : " · confiança " + confidence));
        l.getStyleClass().addAll("chip", "chip-ai");
        Tooltip.install(l, new Tooltip("Texto escrito pela IA generativa (Qwen3 local, via Ollama) a partir dos dados desta coleta, do relatório ABB e do histórico."));
        return l;
    }

    /** Botões de avaliação: o agente usa o feedback nas próximas análises. */
    public static HBox feedbackRow(String causeId, String text) {
        Label q = muted("Este texto ajudou?");
        Button up = new Button("👍 Útil");
        Button down = new Button("👎 Não ajudou");
        Label done = muted("");
        up.getStyleClass().add("fb-button");
        down.getStyleClass().add("fb-button");
        HBox row = new HBox(8, q, up, down, done);
        row.setAlignment(Pos.CENTER_LEFT);
        Consumer<String> send = rating -> {
            javafx.scene.control.TextInputDialog d = new javafx.scene.control.TextInputDialog();
            d.setTitle("Feedback para o agente");
            d.setHeaderText(rating.equals("up") ? "O que foi útil? (opcional)" : "O que estava errado ou faltou? (opcional)");
            d.setContentText("Comentário:");
            String c = d.showAndWait().orElse(null);
            if (c == null) return;
            if (feedback != null) feedback.send(causeId, rating, c, text);
            up.setDisable(true);
            down.setDisable(true);
            done.setText("Obrigado! O agente vai considerar isso nas próximas análises.");
        };
        up.setOnAction(e -> send.accept("up"));
        down.setOnAction(e -> send.accept("down"));
        return row;
    }

    /** Painel recolhido com a parte técnica (para o especialista ABB). */
    public static TitledPane details(Map<String, Object> g) {
        VBox v = new VBox(6);
        List<Object> merged = list(g, "merged");
        if (!merged.isEmpty()) v.getChildren().add(muted("Causas agrupadas: " + String.join(" · ", merged.stream().map(String::valueOf).toList())));
        TableView<Map<String, Object>> t = table(maps(g, "kpis"), 6,
                col("KPI (MCS Analyzer)", "kpi", 330), numCol("Erros", "errors", 70), numCol("Avisos", "warnings", 70),
                numCol("Incertos", "uncertain", 75));
        v.getChildren().add(t);
        List<Object> assets = list(g, "assets");
        if (!assets.isEmpty()) {
            Label a = muted("Ativos: " + String.join(", ", assets.stream().map(String::valueOf).toList()));
            v.getChildren().add(a);
        }
        List<Object> ev = list(g, "evidence");
        if (!ev.isEmpty()) {
            v.getChildren().add(muted("Evidências:"));
            for (Object e : ev) {
                Label l = new Label("• " + e);
                l.getStyleClass().add("mono");
                l.setWrapText(true);
                v.getChildren().add(l);
            }
        }
        List<Map<String, Object>> abb = maps(g, "abb");
        if (!abb.isEmpty()) v.getChildren().add(abbBox(abb));
        TitledPane tp = new TitledPane("Detalhes técnicos", v);
        tp.setExpanded(false);
        tp.getStyleClass().add("details");
        return tp;
    }

    /** Achados e recomendações do relatório Word da ABB (texto original do relatório). */
    public static VBox abbBox(List<Map<String, Object>> abb) {
        VBox v = new VBox(6);
        v.getChildren().add(muted("Do relatório Word da ABB (texto original):"));
        for (Map<String, Object> a : abb) {
            Label k = new Label(str(a, "kpi"));
            k.getStyleClass().add("abb-kpi");
            Label f = new Label("Achado: " + str(a, "finding"));
            f.setWrapText(true);
            f.getStyleClass().add("body");
            Label r = new Label("Recomendação: " + str(a, "recommendation"));
            r.setWrapText(true);
            r.getStyleClass().add("abb-rec");
            VBox b = new VBox(3, k, f, r);
            if (!str(a, "reference").isEmpty()) b.getChildren().add(muted("Referência: " + str(a, "reference")));
            b.getStyleClass().add("abb-box");
            v.getChildren().add(b);
        }
        return v;
    }

    // ---------------- tabelas ----------------
    public static TableColumn<Map<String, Object>, String> col(String title, String key, double width) {
        TableColumn<Map<String, Object>, String> c = new TableColumn<>(title);
        c.setCellValueFactory(d -> new SimpleStringProperty(cellText(d.getValue().get(key))));
        c.setPrefWidth(width);
        return c;
    }

    public static TableColumn<Map<String, Object>, String> col(String title, Function<Map<String, Object>, String> f, double width) {
        TableColumn<Map<String, Object>, String> c = new TableColumn<>(title);
        c.setCellValueFactory(d -> new SimpleStringProperty(f.apply(d.getValue())));
        c.setPrefWidth(width);
        return c;
    }

    public static TableColumn<Map<String, Object>, Number> numCol(String title, String key, double width) {
        return numCol(title, key, width, 0);
    }

    public static TableColumn<Map<String, Object>, Number> numCol(String title, String key, double width, int dec) {
        TableColumn<Map<String, Object>, Number> c = new TableColumn<>(title);
        c.setCellValueFactory(d -> new SimpleObjectProperty<>(num(d.getValue(), key)));
        c.setCellFactory(x -> new TableCell<>() {
            @Override protected void updateItem(Number v, boolean empty) {
                super.updateItem(v, empty);
                setText(empty || v == null ? "" : fmt(v.doubleValue(), dec));
                setAlignment(Pos.CENTER_RIGHT);
            }
        });
        c.setComparator((a, b) -> Double.compare(a == null || Double.isNaN(a.doubleValue()) ? -1 : a.doubleValue(),
                b == null || Double.isNaN(b.doubleValue()) ? -1 : b.doubleValue()));
        c.setPrefWidth(width);
        return c;
    }

    /** Coluna de nível com cor (texto + cor, nunca só cor). */
    public static TableColumn<Map<String, Object>, String> levelCol(String title, String key, double width) {
        TableColumn<Map<String, Object>, String> c = col(title, key, width);
        c.setCellFactory(x -> new TableCell<>() {
            @Override protected void updateItem(String v, boolean empty) {
                super.updateItem(v, empty);
                getStyleClass().removeIf(s -> s.startsWith("cell-lvl"));
                setText(empty ? "" : v);
                if (!empty && v != null && !v.isEmpty()) getStyleClass().add("cell-" + levelClass(v));
            }
        });
        return c;
    }

    @SafeVarargs
    public static TableView<Map<String, Object>> table(List<Map<String, Object>> rows, int visibleRows,
                                                       TableColumn<Map<String, Object>, ?>... cols) {
        TableView<Map<String, Object>> t = new TableView<>(FXCollections.observableArrayList(rows));
        t.getColumns().addAll(cols);
        t.setColumnResizePolicy(TableView.CONSTRAINED_RESIZE_POLICY);
        double h = 30 + 26 * Math.max(1, Math.min(visibleRows, rows.size()));
        t.setPrefHeight(h);
        t.setMinHeight(h);
        t.setPlaceholder(muted("Nada a mostrar."));
        return t;
    }

    static String cellText(Object v) {
        if (v == null) return "";
        if (v instanceof Double d) return d == Math.rint(d) ? String.valueOf(d.longValue()) : fmt(d, 1);
        if (v instanceof List<?> l) return String.join("; ", l.stream().map(String::valueOf).toList());
        if (v instanceof Boolean b) return b ? "sim" : "não";
        return String.valueOf(v);
    }

    // ---------------- gráficos ----------------
    /** Barras horizontais (categoria no eixo Y). */
    public static BarChart<Number, String> hbar(String title, List<String> cats, List<Double> vals, String xLabel, String styleClass) {
        NumberAxis x = new NumberAxis();
        x.setLabel(xLabel);
        CategoryAxis y = new CategoryAxis();
        BarChart<Number, String> ch = new BarChart<>(x, y);
        ch.setTitle(title);
        ch.setLegendVisible(false);
        ch.setAnimated(false);
        XYChart.Series<Number, String> s = new XYChart.Series<>();
        for (int k = cats.size() - 1; k >= 0; k--) {
            XYChart.Data<Number, String> d = new XYChart.Data<>(vals.get(k), cats.get(k));
            s.getData().add(d);
        }
        ch.getData().add(s);
        for (XYChart.Data<Number, String> d : s.getData()) {
            Tooltip.install(d.getNode(), new Tooltip(d.getYValue() + ": " + fmt(d.getXValue().doubleValue(), 1)));
            if (styleClass != null) d.getNode().getStyleClass().add(styleClass);
        }
        ch.setPrefHeight(Math.max(220, 60 + 30 * cats.size()));
        ch.setMinHeight(ch.getPrefHeight());
        ch.getStyleClass().add("chart-card");
        return ch;
    }

    public static String shorten(String s, int n) {
        return s.length() <= n ? s : s.substring(0, n - 1) + "…";
    }
}
