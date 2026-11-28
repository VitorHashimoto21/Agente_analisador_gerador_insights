package com.agente800xa;

import static com.agente800xa.Json.*;

import java.awt.image.BufferedImage;
import java.io.File;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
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
import javafx.scene.control.ScrollPane;
import javafx.scene.control.ToggleButton;
import javafx.scene.control.ToggleGroup;
import javafx.scene.image.PixelReader;
import javafx.scene.image.WritableImage;
import javafx.scene.layout.BorderPane;
import javafx.scene.layout.HBox;
import javafx.scene.layout.Priority;
import javafx.scene.layout.Region;
import javafx.scene.layout.VBox;
import javafx.stage.DirectoryChooser;
import javafx.stage.Stage;

/**
 * Agente 800xA – Insights. Lê output/index.json e output/analysis_<cliente>.json gerados pelo motor Python.
 *
 * Execução: mvn javafx:run (na pasta app-javafx). A pasta raiz do projeto é detectada automaticamente
 * (ou -Dagente.root=/caminho). Modo de captura de telas: --snapshot <pasta>.
 */
public class App extends Application {
    private static final Map<String, String> PAGES = new LinkedHashMap<>();
    static {
        PAGES.put("visao_geral", "Visão geral");
        PAGES.put("saude", "Saúde do sistema");
        PAGES.put("riscos", "Riscos");
        PAGES.put("atualizacoes", "Atualizações");
        PAGES.put("manutencao", "Manutenção");
    }

    private File root;
    private final BorderPane shell = new BorderPane();
    private final ScrollPane content = new ScrollPane();
    private final ComboBox<String> clientBox = new ComboBox<>();
    private final Label collectedLabel = new Label();
    private final Label status = new Label();
    private final ToggleGroup nav = new ToggleGroup();
    private final Map<String, ToggleButton> navButtons = new LinkedHashMap<>();
    private Map<String, Object> analysis;
    private String currentPage = "visao_geral";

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
        shell.setLeft(sideNav());
        content.setFitToWidth(true);
        content.getStyleClass().add("content");
        shell.setCenter(content);
        Scene scene = new Scene(shell, 1360, 860);
        scene.getStylesheets().add(getClass().getResource("/com/agente800xa/app.css").toExternalForm());
        stage.setTitle("Agente 800xA – Insights");
        stage.setScene(scene);
        loadIndex();
        if (snap >= 0) {
            snapshotAll(stage, scene, new File(raw.get(snap + 1)));
            return;
        }
        stage.show();
    }

    // ---------------- layout ----------------
    private Node topBar() {
        Label title = new Label("Agente 800xA");
        title.getStyleClass().add("app-title");
        Label sub = new Label("Insights de KPIs ABB System 800xA");
        sub.getStyleClass().add("app-sub");
        VBox brand = new VBox(0, title, sub);
        clientBox.setOnAction(e -> { if (clientBox.getValue() != null) loadClient(clientBox.getValue()); });
        clientBox.setPrefWidth(180);
        Button importBtn = new Button("Importar coletas…");
        importBtn.setOnAction(e -> chooseAndRun(false));
        Button retrain = new Button("Reanalisar e retreinar");
        retrain.setOnAction(e -> runEngine(new File(root, "data/800xA/brutos"), true));
        Region sp = new Region();
        HBox.setHgrow(sp, Priority.ALWAYS);
        Label cl = new Label("Cliente:");
        HBox bar = new HBox(12, brand, sp, status, collectedLabel, cl, clientBox, importBtn, retrain);
        bar.setAlignment(Pos.CENTER_LEFT);
        bar.setPadding(new Insets(10, 18, 10, 18));
        bar.getStyleClass().add("top-bar");
        collectedLabel.getStyleClass().add("muted-light");
        status.getStyleClass().add("muted-light");
        return bar;
    }

    private Node sideNav() {
        VBox v = new VBox(4);
        v.setPadding(new Insets(16, 10, 16, 10));
        v.getStyleClass().add("side-nav");
        int n = 1;
        for (Map.Entry<String, String> e : PAGES.entrySet()) {
            ToggleButton b = new ToggleButton(n++ + "  " + e.getValue());
            b.setToggleGroup(nav);
            b.setMaxWidth(Double.MAX_VALUE);
            b.getStyleClass().add("nav-button");
            b.setOnAction(x -> { if (!b.isSelected()) b.setSelected(true); showPage(e.getKey()); });
            navButtons.put(e.getKey(), b);
            v.getChildren().add(b);
        }
        navButtons.get("visao_geral").setSelected(true);
        v.setPrefWidth(230);
        return v;
    }

    // ---------------- dados ----------------
    private void loadIndex() {
        clientBox.getItems().clear();
        File idx = new File(root, "output/index.json");
        if (!idx.exists()) {
            content.setContent(Ui.card(Ui.h2("Nenhuma análise encontrada"),
                    Ui.text("Clique em “Importar coletas…” e escolha a pasta com as exportações .xlsx do MCS Analyzer."),
                    Ui.muted("Procurado em: " + idx.getAbsolutePath())));
            return;
        }
        try {
            Object j = Json.parse(Files.readString(idx.toPath(), StandardCharsets.UTF_8));
            for (Map<String, Object> c : maps(j, "clients")) clientBox.getItems().add(str(c, "client"));
            if (!clientBox.getItems().isEmpty()) {
                clientBox.setValue(clientBox.getItems().get(0));
                loadClient(clientBox.getValue());
            }
        } catch (Exception ex) {
            status.setText("Erro ao ler index.json: " + ex.getMessage());
        }
    }

    private void loadClient(String client) {
        try {
            File f = new File(root, "output/analysis_" + client + ".json");
            analysis = obj(Json.parse(Files.readString(f.toPath(), StandardCharsets.UTF_8)));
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
            default -> Pages::overview;
        };
        content.setContent(b.apply(analysis, go));
        content.setVvalue(0);
    }

    // ---------------- motor ----------------
    private void chooseAndRun(boolean retrain) {
        DirectoryChooser dc = new DirectoryChooser();
        dc.setTitle("Pasta com as exportações .xlsx (todos os KPIs)");
        File def = new File(root, "data/800xA/brutos");
        if (def.isDirectory()) dc.setInitialDirectory(def);
        File dir = dc.showDialog(shell.getScene().getWindow());
        if (dir != null) runEngine(dir, retrain);
    }

    private void runEngine(File input, boolean retrain) {
        Task<Integer> t = new Task<>() {
            @Override protected Integer call() throws Exception {
                return EngineRunner.analyze(root, input, retrain, line -> Platform.runLater(() -> status.setText(line)));
            }
        };
        t.setOnSucceeded(e -> {
            status.setText(t.getValue() == 0 ? "Análise concluída." : "O motor terminou com erro (código " + t.getValue() + ").");
            String keep = clientBox.getValue();
            loadIndex();
            if (keep != null && clientBox.getItems().contains(keep)) clientBox.setValue(keep);
        });
        t.setOnFailed(e -> status.setText("Não foi possível rodar o Python: " + t.getException().getMessage()
                + " (defina AGENTE_PYTHON com o caminho do python)"));
        status.setText("Analisando " + input.getName() + "…");
        Thread th = new Thread(t, "engine");
        th.setDaemon(true);
        th.start();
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
        WritableImage full = scene.snapshot(null);
        write(full, new File(dir, "janela.png"));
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
