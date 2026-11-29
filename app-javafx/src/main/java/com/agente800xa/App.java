package com.agente800xa;

import static com.agente800xa.Json.*;

import java.awt.image.BufferedImage;
import java.io.File;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.function.BiFunction;
import java.util.function.Consumer;

import javafx.application.Application;
import javafx.application.Platform;
import javafx.concurrent.Task;
import javafx.geometry.Insets;
import javafx.geometry.Pos;
import javafx.scene.Node;
import javafx.scene.Scene;
import javafx.scene.SnapshotParameters;
import javafx.scene.control.Button;
import javafx.scene.control.ComboBox;
import javafx.scene.control.Label;
import javafx.scene.control.ProgressIndicator;
import javafx.scene.control.ScrollPane;
import javafx.scene.control.TextArea;
import javafx.scene.control.ToggleButton;
import javafx.scene.control.ToggleGroup;
import javafx.scene.image.Image;
import javafx.scene.image.ImageView;
import javafx.scene.image.PixelReader;
import javafx.scene.image.WritableImage;
import javafx.scene.input.TransferMode;
import javafx.scene.layout.BorderPane;
import javafx.scene.layout.HBox;
import javafx.scene.layout.Priority;
import javafx.scene.layout.Region;
import javafx.scene.layout.StackPane;
import javafx.scene.layout.VBox;
import javafx.stage.FileChooser;
import javafx.stage.Stage;

/**
 * ABB Attention Intelligence – insights da coleta do System 800xA.
 *
 * O app abre vazio. O usuário envia o Excel (dados) e o Word (contexto) de cada coleta pelo botão ou arrastando
 * para a janela. Os arquivos vão para a biblioteca (sem sobrescrever) e o motor faz: análise preditiva -> insights
 * -> dashboard -> roadmap.
 *
 * Execução: mvn javafx:run (na pasta app-javafx). A raiz do projeto é detectada automaticamente
 * (ou -Dagente.root=/caminho). Modo de captura de telas: --snapshot <pasta> (usa output/ existente).
 */
public class App extends Application {
    private static final Map<String, String> PAGES = new LinkedHashMap<>();
    static {
        PAGES.put("visao_geral", "Visão geral");
        PAGES.put("saude", "Saúde do sistema");
        PAGES.put("riscos", "Riscos");
        PAGES.put("atualizacoes", "Atualizações");
        PAGES.put("manutencao", "Manutenção");
        PAGES.put("roadmap", "Roadmap de ações");
        PAGES.put("arquivos", "Arquivos e contexto");
    }

    private File root;
    private final BorderPane shell = new BorderPane();
    private final ScrollPane content = new ScrollPane();
    private final ComboBox<String> clientBox = new ComboBox<>();
    private final Label collectedLabel = new Label();
    private final Label status = new Label();
    private final ToggleGroup nav = new ToggleGroup();
    private final Map<String, ToggleButton> navButtons = new LinkedHashMap<>();
    private final Button retrainBtn = new Button("Reanalisar e retreinar");
    private final Button reportBtn = new Button("Gerar relatório");
    private Node sideNav;
    private Map<String, Object> analysis;
    private String currentPage = "visao_geral";
    private List<File> lastInputs = new ArrayList<>();
    private boolean busy = false;
    private Object indexJson;
    private static final String[] STEPS = {"Recebendo os arquivos", "Análise preditiva", "Gerando insights", "Montando o dashboard", "Roadmap de ações"};

    public static void main(String[] args) { launch(args); }

    static File findRoot() {
        String prop = System.getProperty("agente.root");
        if (prop != null) return new File(prop);
        File cwd = new File(System.getProperty("user.dir")).getAbsoluteFile();
        for (File f = cwd; f != null; f = f.getParentFile())
            if (new File(f, "engine").isDirectory() && new File(f, "app-javafx").isDirectory()) return f;
        return cwd;
    }

    @Override
    public void start(Stage stage) throws Exception {
        root = findRoot();
        List<String> raw = getParameters().getRaw();
        int snap = raw.indexOf("--snapshot");
        shell.setTop(topBar());
        sideNav = sideNav();
        content.setFitToWidth(true);
        content.getStyleClass().add("content");
        shell.setCenter(content);
        enableDragAndDrop();
        Scene scene = new Scene(shell, 1360, 860);
        scene.getStylesheets().add(getClass().getResource("/com/agente800xa/app.css").toExternalForm());
        stage.setTitle("ABB Attention Intelligence");
        stage.getIcons().add(new Image(getClass().getResourceAsStream("/com/agente800xa/abb_logo.png")));
        stage.setScene(scene);
        if (snap >= 0) {
            loadIndex();
            snapshotAll(stage, scene, new File(raw.get(snap + 1)));
            return;
        }
        showWelcome();
        stage.show();
    }

    // ---------------- layout ----------------
    static final double NAV_WIDTH = 236;

    private Node topBar() {
        ImageView logo = new ImageView(new Image(getClass().getResourceAsStream("/com/agente800xa/abb_logo.png")));
        logo.setFitHeight(28);
        logo.setPreserveRatio(true);
        logo.setSmooth(true);
        Region divider = new Region();
        divider.getStyleClass().add("brand-divider");
        divider.setPrefHeight(34);
        divider.setMaxHeight(34);
        Label title = new Label("Attention Intelligence");
        title.getStyleClass().add("app-title");
        Label sub = new Label("Insights de KPIs do System 800xA");
        sub.getStyleClass().add("app-sub");
        VBox names = new VBox(0, title, sub);
        names.setAlignment(Pos.CENTER_LEFT);
        HBox brand = new HBox(16, logo, divider, names);
        brand.setAlignment(Pos.CENTER_LEFT);
        brand.setMinWidth(Region.USE_PREF_SIZE);
        clientBox.setOnAction(e -> { if (clientBox.getValue() != null) loadClient(clientBox.getValue()); });
        clientBox.setPrefWidth(180);
        clientBox.setPromptText("—");
        Button importBtn = new Button("Enviar arquivos…");
        importBtn.getStyleClass().add("primary");
        importBtn.setOnAction(e -> chooseFiles());
        retrainBtn.setText("Reanalisar");
        retrainBtn.setOnAction(e -> runEngine(List.of(), false));
        retrainBtn.setDisable(libraryCount() == 0);
        reportBtn.setOnAction(e -> generateReport());
        reportBtn.setDisable(analysis == null);
        Region sp = new Region();
        HBox.setHgrow(sp, Priority.ALWAYS);
        Label cl = new Label("Cliente");
        HBox bar = new HBox(12, brand, sp, status, collectedLabel, cl, clientBox, importBtn, retrainBtn, reportBtn);
        bar.setAlignment(Pos.CENTER_LEFT);
        bar.setPadding(new Insets(12, 20, 12, 22));
        bar.getStyleClass().add("top-bar");
        collectedLabel.getStyleClass().add("muted-light");
        status.getStyleClass().add("muted-light");
        status.setMaxWidth(420);
        // filete: trecho vermelho ABB alinhado ao menu lateral + linha cinza no resto
        Region accent = new Region();
        accent.getStyleClass().add("top-rule-accent");
        accent.setMinSize(NAV_WIDTH, 3);
        accent.setPrefSize(NAV_WIDTH, 3);
        accent.setMaxHeight(3);
        Region rule = new Region();
        rule.getStyleClass().add("top-rule");
        HBox.setHgrow(rule, Priority.ALWAYS);
        HBox rules = new HBox(accent, rule);
        rules.setAlignment(Pos.BOTTOM_LEFT);
        rules.setStyle("-fx-background-color: white;");
        return new VBox(bar, rules);
    }

    private Node sideNav() {
        VBox v = new VBox(4);
        v.setPadding(new Insets(18, 0, 16, 0));
        v.getStyleClass().add("side-nav");
        for (Map.Entry<String, String> e : PAGES.entrySet()) {
            ToggleButton b = new ToggleButton(e.getValue());
            b.setToggleGroup(nav);
            b.setMaxWidth(Double.MAX_VALUE);
            b.getStyleClass().add("nav-button");
            b.setOnAction(x -> { if (!b.isSelected()) b.setSelected(true); showPage(e.getKey()); });
            navButtons.put(e.getKey(), b);
            v.getChildren().add(b);
        }
        navButtons.get("visao_geral").setSelected(true);
        v.setPrefWidth(NAV_WIDTH);
        v.setMinWidth(NAV_WIDTH);
        return v;
    }

    /** Tela inicial: nada analisado ainda. Fundo com a identidade ABB e o cartão de envio. */
    private void showWelcome() {
        analysis = null;
        reportBtn.setDisable(true);
        shell.setLeft(null);
        clientBox.getItems().clear();
        collectedLabel.setText("");
        Label h = new Label("Envie a coleta do cliente para começar");
        h.getStyleClass().add("welcome-title");
        h.setWrapText(true);
        Label t = Ui.text("O agente faz a análise preditiva, gera os insights, monta o dashboard e o roadmap de ações. "
                + "Cada coleta exportada do MCS Analyzer tem dois arquivos; envie os dois juntos.");
        t.setMaxWidth(600);

        Label xl = new Label("Excel com os dados");
        xl.getStyleClass().add("file-type");
        Label xlh = Ui.muted("“Cliente X - todos os KPIs.xlsx”");
        Label wd = new Label("Word com o contexto");
        wd.getStyleClass().add("file-type");
        Label wdh = Ui.muted("“…Performance_Detailed….docx”");
        VBox c1 = new VBox(2, xl, xlh), c2 = new VBox(2, wd, wdh);
        HBox types = new HBox(40, c1, c2);
        types.setAlignment(Pos.CENTER);
        Button b = new Button("Enviar arquivos…");
        b.getStyleClass().addAll("primary", "big");
        b.setOnAction(e -> chooseFiles());
        Label drop = new Label("ou arraste os arquivos para esta janela");
        drop.getStyleClass().add("drop-zone-label");
        VBox zone = new VBox(18, types, b, drop);
        zone.setAlignment(Pos.CENTER);
        zone.setPadding(new Insets(28, 24, 26, 24));
        zone.getStyleClass().add("drop-zone");

        Label tip = Ui.muted("Com duas ou mais coletas do mesmo cliente, em datas diferentes, o agente mostra a tendência entre as avaliações.");
        tip.setMaxWidth(600);
        VBox box = new VBox(18, h, t, zone, tip);
        int n = libraryCount();
        if (n > 0) {
            Button open = new Button("Abrir análise da biblioteca");
            open.setOnAction(e -> { if (!loadIndex()) runEngine(List.of(), false); });
            Button clr = new Button("Limpar biblioteca…");
            clr.getStyleClass().add("danger");
            clr.setOnAction(e -> confirmClear());
            open.setMinWidth(Region.USE_PREF_SIZE);
            clr.setMinWidth(Region.USE_PREF_SIZE);
            Label lib = Ui.muted("Biblioteca: " + n + " arquivo(s) já enviados. Novos envios são somados, sem sobrescrever.");
            HBox libBtns = new HBox(10, open, clr);
            libBtns.setAlignment(Pos.CENTER_LEFT);
            Region sep = new Region();
            sep.getStyleClass().add("top-rule");
            box.getChildren().addAll(sep, new VBox(10, lib, libBtns));
        }
        box.setAlignment(Pos.CENTER_LEFT);
        box.getStyleClass().add("welcome-card");
        box.setMaxWidth(720);
        box.setMaxHeight(Region.USE_PREF_SIZE);
        box.setPadding(new Insets(36, 40, 32, 40));
        StackPane wrap = new StackPane(box);
        wrap.getStyleClass().add("welcome");
        wrap.setPadding(new Insets(40, 24, 40, 24));
        wrap.minHeightProperty().bind(content.heightProperty().subtract(2));
        content.setContent(wrap);
    }

    /** Tela de espera enquanto o motor roda. */
    private final List<Label> stepLabels = new ArrayList<>();

    private TextArea showProgress(List<File> inputs) {
        ProgressIndicator pi = new ProgressIndicator();
        pi.setPrefSize(64, 64);
        Label h = Ui.h1(inputs.isEmpty() ? "Analisando a biblioteca…" : "Recebendo e analisando " + inputs.size() + " arquivo(s)…");
        stepLabels.clear();
        HBox steps = new HBox(8);
        steps.setAlignment(Pos.CENTER);
        for (int i = 0; i < STEPS.length; i++) {
            Label l = new Label((i + 1) + ". " + STEPS[i]);
            l.getStyleClass().add("step");
            stepLabels.add(l);
            steps.getChildren().add(l);
        }
        StringBuilder names = new StringBuilder();
        for (File f : inputs) names.append("• ").append(f.getName()).append('\n');
        Label n = Ui.muted(names.toString().trim());
        TextArea log = new TextArea();
        log.setEditable(false);
        log.setPrefRowCount(8);
        log.setMaxWidth(720);
        log.getStyleClass().add("log");
        VBox box = new VBox(16, pi, h, steps, n, Ui.muted("Isso leva de alguns segundos a 1 minuto por planilha."), log);
        box.setAlignment(Pos.CENTER);
        box.setPadding(new Insets(60, 24, 24, 24));
        shell.setLeft(null);
        content.setContent(box);
        return log;
    }

    private void enableDragAndDrop() {
        shell.setOnDragOver(e -> {
            if (!busy && e.getDragboard().hasFiles()) e.acceptTransferModes(TransferMode.COPY);
            e.consume();
        });
        shell.setOnDragDropped(e -> {
            List<File> files = new ArrayList<>();
            if (e.getDragboard().hasFiles())
                for (File f : e.getDragboard().getFiles())
                    if (f.getName().toLowerCase().endsWith(".xlsx") || f.getName().toLowerCase().endsWith(".docx")) files.add(f);
            e.setDropCompleted(!files.isEmpty());
            e.consume();
            if (files.isEmpty()) status.setText("Arraste os arquivos .xlsx (dados) e .docx (contexto) do MCS Analyzer.");
            else runEngine(files, false);
        });
    }

    // ---------------- dados ----------------
    private boolean loadIndex() {
        clientBox.getItems().clear();
        File idx = new File(root, "output/index.json");
        if (!idx.exists()) return false;
        try {
            Object j = Json.parse(Files.readString(idx.toPath(), StandardCharsets.UTF_8));
            indexJson = j;
            for (Map<String, Object> c : maps(j, "clients")) clientBox.getItems().add(str(c, "client"));
            if (clientBox.getItems().isEmpty()) return false;
            shell.setLeft(sideNav);
            clientBox.setValue(clientBox.getItems().get(0));
            loadClient(clientBox.getValue());
            return true;
        } catch (Exception ex) {
            status.setText("Erro ao ler os resultados: " + ex.getMessage());
            return false;
        }
    }

    private void loadClient(String client) {
        try {
            File f = new File(root, "output/analysis_" + client + ".json");
            analysis = obj(Json.parse(Files.readString(f.toPath(), StandardCharsets.UTF_8)));
            reportBtn.setDisable(false);
            String when = str(analysis, "collected_at");
            collectedLabel.setText("Coleta: " + (when.length() >= 10 ? when.substring(0, 10) : "?")
                    + "  ·  " + str(analysis, "collections_found") + " avaliação(ões)");
            showPage(currentPage);
        } catch (Exception ex) {
            status.setText("Erro ao abrir análise de " + client + ": " + ex.getMessage());
        }
    }

    private void showPage(String key) {
        currentPage = key;
        navButtons.get(key).setSelected(true);
        if (analysis == null) return;
        Consumer<String> go = this::showPage;
        BiFunction<Map<String, Object>, Consumer<String>, Node> b = switch (key) {
            case "saude" -> Pages::health;
            case "riscos" -> Pages::risks;
            case "atualizacoes" -> Pages::updates;
            case "manutencao" -> Pages::maintenance;
            case "roadmap" -> Pages::roadmap;
            case "arquivos" -> (x, y) -> Pages.files(x, indexJson, this::confirmClear);
            default -> Pages::overview;
        };
        content.setContent(b.apply(analysis, go));
        content.setVvalue(0);
    }

    // ---------------- relatório PDF ----------------
    /** Pergunta onde salvar e gera o relatório executivo de uma página do cliente aberto. */
    private void generateReport() {
        if (busy || analysis == null) return;
        String client = str(analysis, "client");
        String when = str(analysis, "collected_at");
        FileChooser fc = new FileChooser();
        fc.setTitle("Salvar relatório executivo (PDF)");
        fc.getExtensionFilters().add(new FileChooser.ExtensionFilter("Relatório PDF (*.pdf)", "*.pdf"));
        fc.setInitialFileName("Relatorio_" + client.replaceAll("[^A-Za-z0-9_-]", "_")
                + (when.length() >= 10 ? "_" + when.substring(0, 10) : "") + ".pdf");
        File downloads = new File(System.getProperty("user.home"), "Downloads");
        if (downloads.isDirectory()) fc.setInitialDirectory(downloads);
        File pdf = fc.showSaveDialog(shell.getScene().getWindow());
        if (pdf == null) return;
        if (!pdf.getName().toLowerCase().endsWith(".pdf")) pdf = new File(pdf.getParentFile(), pdf.getName() + ".pdf");
        final File out = pdf;
        busy = true;
        reportBtn.setDisable(true);
        status.setText("Gerando relatório…");
        StringBuilder log = new StringBuilder();
        Task<Integer> t = new Task<>() {
            @Override protected Integer call() throws Exception {
                return EngineRunner.report(root, client, out, line -> log.append(line).append('\n'));
            }
        };
        t.setOnSucceeded(e -> {
            busy = false;
            reportBtn.setDisable(false);
            if (t.getValue() == 0 && out.exists()) {
                status.setText("Relatório salvo: " + out.getName());
                getHostServices().showDocument(out.toURI().toString());
            } else {
                status.setText("Não foi possível gerar o relatório.");
                showError("Não foi possível gerar o relatório (código " + t.getValue() + ").", log.toString());
            }
        });
        t.setOnFailed(e -> {
            busy = false;
            reportBtn.setDisable(false);
            status.setText("Não foi possível gerar o relatório: " + t.getException().getMessage());
        });
        Thread th = new Thread(t, "report");
        th.setDaemon(true);
        th.start();
    }

    // ---------------- motor ----------------
    private void chooseFiles() {
        if (busy) return;
        FileChooser fc = new FileChooser();
        fc.setTitle("Selecione o Excel (dados) e o Word (contexto) da coleta");
        fc.getExtensionFilters().addAll(
                new FileChooser.ExtensionFilter("Excel e Word do MCS Analyzer (*.xlsx, *.docx)", "*.xlsx", "*.docx"),
                new FileChooser.ExtensionFilter("Excel – dados (*.xlsx)", "*.xlsx"),
                new FileChooser.ExtensionFilter("Word – contexto (*.docx)", "*.docx"));
        if (!lastInputs.isEmpty() && lastInputs.get(0).getParentFile() != null)
            fc.setInitialDirectory(lastInputs.get(0).getParentFile());
        List<File> files = fc.showOpenMultipleDialog(shell.getScene().getWindow());
        if (files != null && !files.isEmpty()) runEngine(files, false);
    }

    private void runEngine(List<File> inputs, boolean retrain) {
        if (busy) return;
        busy = true;
        retrainBtn.setDisable(true);
        TextArea log = showProgress(inputs);
        status.setText("Analisando…");
        Task<Integer> t = new Task<>() {
            @Override protected Integer call() throws Exception {
                return EngineRunner.analyze(root, inputs, retrain, line -> Platform.runLater(() -> {
                    log.appendText(line + "\n");
                    java.util.regex.Matcher m = java.util.regex.Pattern.compile("^\\[etapa (\\d)/5\\]").matcher(line);
                    if (m.find()) markStep(Integer.parseInt(m.group(1)));
                }));
            }
        };
        t.setOnSucceeded(e -> {
            busy = false;
            if (t.getValue() == 0) {
                if (!inputs.isEmpty()) lastInputs = new ArrayList<>(inputs);
                retrainBtn.setDisable(false);
                currentPage = "visao_geral";
                if (loadIndex()) status.setText("Análise concluída.");
                else showError("O motor terminou, mas não gerou resultados.", log.getText());
            } else {
                retrainBtn.setDisable(libraryCount() == 0);
                showError("Não foi possível analisar os arquivos (código " + t.getValue() + ").", log.getText());
            }
        });
        t.setOnFailed(e -> {
            busy = false;
            showError("Não foi possível rodar o Python: " + t.getException().getMessage()
                    + ". Verifique se o Python está instalado (ou defina AGENTE_PYTHON).", log.getText());
        });
        Thread th = new Thread(t, "engine");
        th.setDaemon(true);
        th.start();
    }

    private void showError(String msg, String details) {
        status.setText("Erro na análise.");
        TextArea log = new TextArea(details);
        log.setEditable(false);
        log.setPrefRowCount(12);
        log.getStyleClass().add("log");
        Button again = new Button("Enviar arquivos…");
        again.getStyleClass().add("primary");
        again.setOnAction(e -> chooseFiles());
        VBox box = new VBox(14, Ui.h1("A análise não foi concluída"), Ui.text(msg),
                Ui.muted("Confira se os arquivos são a exportação “todos os KPIs” do MCS Analyzer (.xlsx). Detalhes do motor:"), log, again);
        box.setPadding(new Insets(40, 24, 24, 24));
        box.setMaxWidth(900);
        shell.setLeft(analysis == null ? null : sideNav);
        content.setContent(box);
    }

    private void markStep(int n) {
        for (int i = 0; i < stepLabels.size(); i++) {
            Label l = stepLabels.get(i);
            l.getStyleClass().removeAll("step-done", "step-now");
            if (i < n - 1) l.getStyleClass().add("step-done");
            else if (i == n - 1) l.getStyleClass().add("step-now");
        }
    }

    /** Quantos arquivos já estão na biblioteca (manifest.json). */
    private int libraryCount() {
        File m = new File(EngineRunner.library(root == null ? findRoot() : root), "manifest.json");
        if (!m.exists()) return 0;
        try { return Json.list(Json.parse(Files.readString(m.toPath(), StandardCharsets.UTF_8))).size(); }
        catch (Exception e) { return 0; }
    }

    private void confirmClear() {
        if (busy) return;
        javafx.scene.control.Alert al = new javafx.scene.control.Alert(javafx.scene.control.Alert.AlertType.CONFIRMATION,
                "Apagar todos os arquivos enviados e as análises? Esta ação não pode ser desfeita.",
                javafx.scene.control.ButtonType.CANCEL, javafx.scene.control.ButtonType.OK);
        al.setHeaderText("Limpar biblioteca");
        if (al.showAndWait().orElse(javafx.scene.control.ButtonType.CANCEL) != javafx.scene.control.ButtonType.OK) return;
        busy = true;
        Task<Integer> t = new Task<>() {
            @Override protected Integer call() throws Exception {
                int rc = EngineRunner.clear(root, line -> {});
                File out = new File(root, "output");
                File[] fs = out.listFiles((d, n) -> n.equals("index.json") || (n.startsWith("analysis_") && n.endsWith(".json")));
                if (fs != null) for (File f : fs) f.delete();
                return rc;
            }
        };
        t.setOnSucceeded(e -> { busy = false; indexJson = null; retrainBtn.setDisable(true); status.setText("Biblioteca esvaziada."); showWelcome(); });
        t.setOnFailed(e -> { busy = false; status.setText("Não foi possível limpar a biblioteca."); });
        new Thread(t, "clear").start();
    }

    // ---------------- capturas de tela (documentação / testes) ----------------
    private void snapshotAll(Stage stage, Scene scene, File dir) throws Exception {
        dir.mkdirs();
        stage.show();
        for (String client : List.copyOf(clientBox.getItems())) {
            clientBox.setValue(client);
            loadClient(client);
            for (String page : PAGES.keySet()) {
                showPage(page);
                Node n = content.getContent();
                ((Region) n).setPrefWidth(1360 - 230);
                n.applyCss();
                ((Region) n).layout();
                scene.getRoot().applyCss();
                scene.getRoot().layout();
                WritableImage img = n.snapshot(new SnapshotParameters(), null);
                write(img, new File(dir, client + "_" + page + ".png"));
            }
        }
        write(scene.snapshot(null), new File(dir, "janela.png"));
        showWelcome();
        scene.getRoot().applyCss();
        scene.getRoot().layout();
        write(scene.snapshot(null), new File(dir, "inicio.png"));
        showProgress(List.of(new File("Cliente Halliday - todos os KPIs.xlsx"), new File("Cliente Halliday_Performance_Detailed_AllResults_English.docx")));
        markStep(3);
        scene.getRoot().applyCss();
        scene.getRoot().layout();
        write(scene.snapshot(null), new File(dir, "analisando.png"));
        Platform.exit();
    }

    private static void write(WritableImage img, File f) throws Exception {
        int w = (int) img.getWidth(), h = (int) img.getHeight();
        BufferedImage bi = new BufferedImage(w, h, BufferedImage.TYPE_INT_ARGB);
        PixelReader pr = img.getPixelReader();
        for (int y = 0; y < h; y++) for (int x = 0; x < w; x++) bi.setRGB(x, y, pr.getArgb(x, y));
        javax.imageio.ImageIO.write(bi, "png", f);
    }
}
