const url_GP = "/gp/parque"

function atualizarPagina() {
    fetch(url_GP)
        .then(r => {
            if (!r.ok) throw new Error(`HTTP ${r.status}`);
            return r.json();
        })
        .then(parque => {
            const lista = document.getElementById("lista_parques");
            lista.replaceChildren(); //apaga o que ja havia em termos de li e span
            const frag = document.createDocumentFragment() //cria um frag fora do DOM para obter mais desempenho
            parque.forEach(async element => {
                const li = document.createElement("li");
                const span = document.createElement("span");
                const span1 = document.createElement("span");
                const span2 = document.createElement("span");
                const span3 = document.createElement("span");
                const span4 = document.createElement("span");
                const button1 = document.createElement("button");
                span.textContent = "/parque: ";
                span1.textContent = "Nome: " + element.nome;
                span2.textContent = " | IP: " + element.ip;
                span3.textContent = " | Porta: " + element.porta;
                span4.textContent = " | Atualizado: " + element.atualizado;
                button1.textContent = "Carregar informação";
                li.append(span, span1, span2, span3, span4);
                li.appendChild(document.createElement("br"));
                li.append(button1);
                li.appendChild(document.createElement("br"));

                const detalhes = document.createElement("div");
                li.appendChild(detalhes);
                frag.appendChild(li); //todo o li é colocado no fragmento
                button1.addEventListener("click", click_parque)

                async function click_parque() {
                    detalhes.replaceChildren(); //apaga /info/custo/stats anteriores para evitar duplicacao de dados
                    fetch(`http://${element.ip}:${element.porta}/info`)
                        .then(r => {
                            if (!r.ok) throw new Error(`HTTP ${r.status}`);
                            return r.json();
                        })
                        .then(info => {
                            const span = document.createElement("span");
                            const span1 = document.createElement("span");
                            const span2 = document.createElement("span");
                            const span3 = document.createElement("span");
                            const span4 = document.createElement("span");
                            const span5 = document.createElement("span");
                            const span6 = document.createElement("span");
                            const span7 = document.createElement("span");
                            const span8 = document.createElement("span");
                            span.textContent = "/info: ";
                            span1.textContent = "Nome: " + info.nome;
                            span2.textContent = " | Lotação: " + info["lotação"];
                            span3.textContent = " | Livre: " + info.livre;
                            span4.textContent = " | Tarifa_base: " + info.tarifa_base;
                            span5.textContent = " | Tarifa/h: " + info["tarifa/h"];
                            span6.textContent = " | Tarifa_max: " + info.tarifa_max;
                            span7.textContent = " | Latitude: " + info.latitude;
                            span8.textContent = " | Longitude: " + info.longitude;
                            detalhes.append(span, span1, span2, span3, span4, span5, span6, span7, span8);
                            detalhes.appendChild(document.createElement("br"));
                            
                        })
                        .catch(e => {
                            detalhes.append("Falha em obter /info.");
                            detalhes.appendChild(document.createElement("br"));
                            console.error("Falha no /info de ", element.nome, e)
                        });
                    const label = document.createElement("label");
                    const input = document.createElement("input");
                    const button2 = document.createElement("button");
                    const spanCusto = document.createElement("span");
                    label.textContent = "Indique o valor em minutos que pretende simular: ";
                    input.type = "number";
                    input.min = 0;
                    input.value = 10;
                    input.id = `tempo-${element.porta}`;
                    button2.textContent = "Calcular custo";
                    detalhes.append(label, input, button2);
                    detalhes.appendChild(document.createElement("br"));
                    detalhes.append(spanCusto);
                    detalhes.appendChild(document.createElement("br"));
                    
                    button2.addEventListener("click", async () => {
                        const tempo = Number(input.value);

                        if (isNaN(tempo) || tempo < 0) {
                            alert("Introduz um tempo válido (minutos ≥ 0).");
                            return;
                        }

                        try {
                            const r = await fetch(`http://${element.ip}:${element.porta}/custo?tempo=${tempo}`);
                            if (!r.ok) throw new Error(`HTTP ${r.status}`);
                            const custo = await r.json();
                            spanCusto.textContent = "/custo: Valor: " + custo.valor;
                            
                        } catch (e) {
                            spanCusto.textContent = "Falha em obter /custo.";
                            console.error("Falha no /custo de ", element.nome, e);
                        }
                    });
                    
                        
                        // /stats
                        fetch(`http://${element.ip}:${element.porta}/stats`)
                            .then(r => {
                                if (r.status === 404) {
                                    console.warn("Endpoint /stats não existe para ", element.nome);
                                    return null;
                                }
                                if (!r.ok) throw new Error(`HTTP ${r.status}`);
                                return r.json();
                            })
                            .then(stats => {
                                if (!stats) return;
                                const span = document.createElement("span");
                                const span1 = document.createElement("span");
                                const span2 = document.createElement("span");
                                const span3 = document.createElement("span");
                                const span4 = document.createElement("span");
                                const span5 = document.createElement("span");
                                const span6 = document.createElement("span");
                                const span7 = document.createElement("span");
                                const span8 = document.createElement("span");
                                span.textContent = "/stats: ";
                                span1.textContent = "Nome: " + stats.name;
                                span2.textContent = " | Capacidade: " + stats.capacity;
                                span3.textContent = " | Lugares Ocupados: " + stats.occupied;
                                span4.textContent = " | Lugares Livres: " + stats.free;
                                span5.textContent = " | Parque Utilizado: " + stats.utilization;
                                span6.textContent = " | Carros por dia: " + stats.sessions_today;
                                span7.textContent = " | Receita hoje: " + stats.revenue_today;
                                span8.textContent = " | Moeda: " + stats.currency;
                                detalhes.append(span, span1, span2, span3, span4, span5, span6, span7, span8);
                            })
                            .catch(e => {
                                console.error("Falha no /stats de ", element.nome, e)
                            });
                }

            });
            lista.appendChild(frag); //insere tudo no DOM
        })
        .catch(e => {
            console.error("Falha no fetch: ", e);
            const lista = document.getElementById("lista_parques");
            lista.replaceChildren();
            const li = document.createElement("li");
            li.textContent = "Não foi possível obter a lista de parques neste momento.";
            lista.appendChild(li)
        });
};
atualizarPagina();
const btnRefresh = document.getElementById("btn_refresh");

btnRefresh.addEventListener("click", () => {
    atualizarPagina();
});
setInterval(atualizarPagina, 100000); //atualizacao automatica (100 segundos)

    //fazer validacao dos endpoints adicionais e colocar "falta" caso eles existam