import pygame
import random
import sys
import math
import csv

# --- Constantes do Jogo ---
LARGURA_TELA = 800
ALTURA_TELA = 600
CHAO_Y = ALTURA_TELA - 50
FPS = 60
PRETO = (0, 0, 0)
BRANCO = (255, 255, 255)
VERMELHO = (255, 0, 0)
VERDE = (0, 150, 0)
AZUL = (0, 0, 255)
LIMITE_FRAMES_SIMULACAO = 10000 # Simula no máximo 3000 frames por geração

# --- Constantes do AG ---
TAMANHO_POPULACAO = 50  # N
TAXA_ELITISMO = 0.20    # K (Top 20% para seleção)
PROBABILIDADE_MUTACAO = 0.05
SIGMA_MUTACAO = 0.5     # Desvio padrão para o ruído Gaussiano

# --- Configuração do Pygame ---
pygame.init()
TELA = pygame.display.set_mode((LARGURA_TELA, ALTURA_TELA))
pygame.display.set_caption("AG Flappy Bird Simulação")
RELOGIO = pygame.time.Clock()
FONTE = pygame.font.Font(None, 30)

# ====================================================================
# 1. REPRESENTAÇÃO GENÉTICA
# ====================================================================

class Genome:
    """Define a estrutura e o comportamento do genoma."""
    def __init__(self, genes=None):
        if genes is None:
            # Genes para o controle do pássaro:
            # 1. Distância Horizontal limite para avaliar o salto. (Quanto maior, mais cedo decide)
            # 2. Offset Vertical alvo em relação ao centro do cano (Offset > 0: mira abaixo do centro)
            self.genes = [
                random.uniform(100, 350), # distancia_x_limite: 100 a 350
                random.uniform(-50, 50)  # offset_y_alvo
            ]
        else:
            self.genes = genes
            
    def __len__(self):
        return len(self.genes)

    def __getitem__(self, key):
        return self.genes[key]

# --- Classe dos Obstáculos (Canos) ---
class Cano:
    """Implementa os canos que se movem e a lógica de colisão."""
    def __init__(self, x, lacuna_y):
        self.x = x
        self.velocidade_x = -3
        self.largura = 60
        self.espaco_lacuna = 160
        self.lacuna_y = lacuna_y  # Centro da lacuna
        self.passado = False
        
        # Cria os retângulos para colisão
        self.retangulo_topo = pygame.Rect(self.x, 0, self.largura, self.lacuna_y - self.espaco_lacuna // 2)
        self.retangulo_base = pygame.Rect(self.x, self.lacuna_y + self.espaco_lacuna // 2, self.largura, ALTURA_TELA - (self.lacuna_y + self.espaco_lacuna // 2))

    def mover(self):
        """Move o cano e seus retângulos."""
        self.x += self.velocidade_x
        self.retangulo_topo.x = self.x
        self.retangulo_base.x = self.x

    def desenhar(self, tela):
        """Desenha os canos na tela."""
        pygame.draw.rect(tela, VERDE, self.retangulo_topo)
        pygame.draw.rect(tela, VERDE, self.retangulo_base)
        
    def fora_da_tela(self):
        """Verifica se o cano saiu da tela (para remoção)."""
        return self.x + self.largura < 0
    
# --- Classe do Agente (Pássaro) ---
class Passaro:
    """Implementa o agente que será evoluído pelo AG."""
    def __init__(self, genome, cor=VERMELHO):
        self.genome = genome
        self.retangulo = pygame.Rect(50, ALTURA_TELA // 2, 20, 20)
        self.velocidade_y = 0
        self.gravidade = 0.3
        self.forca_pulo = -9
        self.cor = cor
        self.vivo = True
        self.frames_sobrevivencia = 0
        self.pontos_cano = 0 # Adicionado contador de canos passados
        self.fitness = 0

    def aplicar_gravidade(self):
        """Aplica a física de queda."""
        if not self.vivo:
            return
        self.velocidade_y += self.gravidade
        self.retangulo.y += int(self.velocidade_y)
        self.frames_sobrevivencia += 1

    def pular(self):
        """Ação de pular."""
        self.velocidade_y = self.forca_pulo

    def decidir_acao(self, canos):
        """
        Lógica de decisão do AG baseada nos genes.
        O agente decide se deve pular usando as distâncias para o próximo cano.
        """
        if not self.vivo:
            return

        proximo_cano = None
        # Encontra o próximo cano que o agente ainda não ultrapassou
        for cano in canos:
            if cano.x + cano.largura > self.retangulo.x:
                proximo_cano = cano
                break

        if proximo_cano:
            # Desempacotando os genes
            distancia_x_limite = self.genome[0]
            offset_y_alvo = self.genome[1]
            
            # 1. Distância Horizontal
            distancia_x = proximo_cano.x - self.retangulo.x
            
            # Se o cano estiver dentro do limite de decisão
            if distancia_x < distancia_x_limite:
                
                # 2. Avaliação Vertical (o agente mira o centro da lacuna + offset)
                alvo_y = proximo_cano.lacuna_y + offset_y_alvo
                
                if self.retangulo.centery > alvo_y:
                    # Se o centro do pássaro estiver abaixo do alvo, ele pula.
                    self.pular()
        
    def desenhar(self, tela):
        """Desenha o pássaro na tela."""
        pygame.draw.rect(tela, self.cor, self.retangulo)

    def verificar_colisao(self, canos):
        """Verifica colisões e mata o agente."""
        # Colisão com o chão ou teto
        if self.retangulo.bottom >= CHAO_Y or self.retangulo.top <= 0:
            self.vivo = False
            
        # Colisão com os canos (Lógica principal)
        for cano in canos:
            if self.retangulo.colliderect(cano.retangulo_topo) or self.retangulo.colliderect(cano.retangulo_base):
                self.vivo = False
                break
        
        # Lógica de Pontuação: verifica se o cano foi passado, independentemente de estar vivo ou não
        for cano in canos:
            if not cano.passado and cano.x + cano.largura < self.retangulo.x:
                self.pontos_cano += 1
                cano.passado = True
        
        # O fitness só é finalizado na morte
        if not self.vivo:
            # NOVO CÁLCULO DE FITNESS: Prioriza canos passados (1000 pts)
            self.fitness = (self.pontos_cano * 1000) + self.frames_sobrevivencia 
            return True
        return False

# --- Ambiente de Simulação (Jogo) ---
class Jogo:
    """Gerencia o ambiente e a simulação para um grupo de agentes."""
    def __init__(self, agentes):
        # AQUI: Mantenha a lista de todos os agentes que participaram
        self.todos_agentes = agentes
        # Crie uma lista separada para gerenciar o estado 'vivo/morto'
        self.agentes_vivos = list(agentes) 
        
        self.canos = []
        self.frames = 0
        self.intervalo_canos = 90
        self.posicao_inicial_cano = 400 
        self._adicionar_cano_inicial()

    def _adicionar_cano(self):
        """Adiciona um novo cano com lacuna aleatória."""
        lacuna_y = random.randint(150, CHAO_Y - 150)
        self.canos.append(Cano(LARGURA_TELA, lacuna_y))

    def _adicionar_cano_inicial(self):
        """Adiciona o primeiro cano em uma posição mais próxima."""
        lacuna_y = random.randint(150, CHAO_Y - 150)
        # O cano inicial começa em uma posição X definida (ex: 300)
        POSICAO_INICIAL_NOVO_CANO = LARGURA_TELA - 100

        self.canos.append(Cano(self.posicao_inicial_cano, lacuna_y))

    def _mover_e_limpar_canos(self):
        """Move os canos e remove os que saíram da tela."""
        canos_para_remover = []
        for cano in self.canos:
            cano.mover()
            if cano.fora_da_tela():
                canos_para_remover.append(cano)
                
        for cano in canos_para_remover:
            self.canos.remove(cano)

    def simular_passo(self, modo_visual=False):
        """Executa um passo (frame) da simulação, garantindo a lógica correta do AG."""

        # 1. VERIFICAÇÃO DE ENCERRAMENTO IMEDIATO
        if not self.agentes_vivos:
            return False # Simulação encerrada

        # 2. IMPLEMENTAÇÃO DO LIMITE DE FRAMES
        # Assumindo que você definiu LIMITE_FRAMES_SIMULACAO no topo do arquivo.
        if self.frames >= LIMITE_FRAMES_SIMULACAO:
            # Mata todos os agentes restantes e finaliza o fitness
            for agente in self.agentes_vivos:
                agente.vivo = False
                agente.verificar_colisao(self.canos) # Finaliza o cálculo do fitness
            return False # Encerra o loop da simulação

        self.frames += 1

        # 3. GERAÇÃO E MOVIMENTO DE OBSTÁCULOS
        # O cano inicial já foi criado no __init__. Aqui, geramos os próximos.
        if len(self.canos) > 0 and self.frames % self.intervalo_canos == 1:
            self._adicionar_cano()
            
        self._mover_e_limpar_canos()

        # 4. INICIALIZAÇÃO DA LISTA TEMPORÁRIA (UNCONDICIONAL)
        proxima_agentes_vivos = [] 

        # 5. LOOP DE PROCESSAMENTO (O CORAÇÃO DO JOGO)
        for agente in self.agentes_vivos:
        
            # A lógica de decisão e movimento só ocorre se ele ainda estiver vivo
            agente.decidir_acao(self.canos) 
            agente.aplicar_gravidade()
            agente.verificar_colisao(self.canos)
        
            if agente.vivo:
                # AQUI ESTÁ O INCREMENTO DO FITNESS DE SOBREVIVÊNCIA
                agente.frames_sobrevivencia += 1
                proxima_agentes_vivos.append(agente)

        # 6. ATUALIZAÇÃO DO ESTADO (FORA DO LOOP)
        self.agentes_vivos = proxima_agentes_vivos 
    
        # 7. CÁLCULO DA PONTUAÇÃO (Usando a lista ATUALIZADA)
        if self.agentes_vivos:
            # Pontuação máxima do cano passado entre os que sobreviveram a este frame.
            self.pontuacao = max(a.pontos_cano for a in self.agentes_vivos) 
        
        # 8. RETORNO
        return len(self.agentes_vivos) > 0
    
    def desenhar_simulacao(self):
        """Desenha todos os elementos do jogo na tela."""
        TELA.fill(BRANCO)
        
        # Desenha o chão
        pygame.draw.line(TELA, PRETO, (0, CHAO_Y), (LARGURA_TELA, CHAO_Y), 5)
        
        # Desenha os canos
        for cano in self.canos:
            cano.desenhar(TELA)
            
        # Desenha os agentes VIVOS (ou o único agente na simulação final)
        for agente in self.agentes_vivos:
            agente.desenhar(TELA)
        
        # Exibe pontuação e número de agentes vivos
        texto_pont = FONTE.render(f"Pontuação: {self.pontuacao}", True, PRETO)
        texto_vivos = FONTE.render(f"Vivos: {len(self.agentes_vivos)}", True, PRETO)
        TELA.blit(texto_pont, (10, 10))
        TELA.blit(texto_vivos, (10, 40))
        
        pygame.display.update()

# ====================================================================
# 3. APLICAÇÃO DOS OPERADORES GENÉTICOS
# ====================================================================

class AlgoritmoGenetico:
    """Gerencia o ciclo de vida da população e a evolução."""
    def __init__(self):
        self.populacao = []
        self.geracao = 0
        self.historico_fitness = [] # NOVO: Lista para armazenar (geração, max_fitness, avg_fitness)
        self.melhor_agente_geracao = None # Garante que está inicializado

    def inicializar_populacao(self):
        """Cria a população inicial com genes aleatórios."""
        print(f"Iniciando população de {TAMANHO_POPULACAO} agentes...")
        self.populacao = [Passaro(Genome(None), cor=AZUL) for _ in range(TAMANHO_POPULACAO)]

    def executar_geracao(self, populacao):
        """Implementa a Função de Fitness (Simulação Headless)."""
        
        jogo = Jogo(populacao) # A populacao original é passada para jogo.todos_agentes
        
        print(f"Simulando Geração {self.geracao}...")
        while jogo.simular_passo(modo_visual=False):
            pass
            
        # CORRIGIDO: Retorna a lista COMPLETA de agentes que participaram.
        return jogo.todos_agentes
        
        # Modo 'headless' (sem renderização) para acelerar o cálculo do fitness
        print(f"Simulando Geração {self.geracao}...")
        while jogo.simular_passo(modo_visual=False):
            if jogo.frames % 1000 == 0:
                for evento in pygame.event.get():
                    if evento.type == pygame.QUIT:
                        pygame.quit()
                        sys.exit()
            pass
            
        # O fitness de cada agente foi calculado em Passaro.verificar_colisao (frames_sobrevivencia)
        return jogo.agentes # Retorna a lista completa de agentes mortos com fitness

    def selecao(self, agentes_avaliados):
        """
        Seleciona os pais usando Elitismo.
        Seleciona o top K agentes com o melhor fitness.
        """
        agentes_avaliados.sort(key=lambda p: p.fitness, reverse=True)
        num_elites = int(TAMANHO_POPULACAO * TAXA_ELITISMO)
        
        elites = agentes_avaliados[:num_elites]
        
        # Armazena o melhor agente (para exibição final)
        self.melhor_agente_geracao = elites[0]
        
        return elites

    def crossover(self, pai1, pai2):
        """
        Gera um novo genoma combinando genes de dois pais (Crossover de Ponto Único).
        """
        tamanho_genoma = len(pai1.genome)
        ponto_corte = random.randint(1, tamanho_genoma - 1)
        
        genes_filho = []
        
        # Primeira parte do Pai 1
        genes_filho.extend(pai1.genome.genes[:ponto_corte])
        # Segunda parte do Pai 2
        genes_filho.extend(pai2.genome.genes[ponto_corte:])
        
        return Genome(genes_filho)

    def mutacao(self, genome):
        """
        Muda um gene aleatoriamente com baixa probabilidade (adição de ruído Gaussiano).
        """
        novo_genes = []
        for gene in genome.genes:
            if random.random() < PROBABILIDADE_MUTACAO:
                # Mutação: Adiciona ruído Gaussiano
                gene += random.gauss(0, SIGMA_MUTACAO)
                # Opcional: manter os genes dentro de seus limites originais (simples re-limitação)
                novo_genes.append(max(-50, min(250, gene)))
            else:
                novo_genes.append(gene)
                
        genome.genes = novo_genes

    def gerar_nova_populacao(self, elites):
        """
        Cria a próxima geração usando seleção, crossover e mutação.
        """
        nova_populacao = []
        
        # 1. Elitismo: Mantém os melhores agentes intactos
        for elite in elites:
            # Recrea o agente elite para a próxima geração (sem o estado de jogo anterior)
            novo_agente_elite = Passaro(elite.genome, cor=VERMELHO)
            nova_populacao.append(novo_agente_elite)
            
        # 2. Preenche o restante da população com descendentes
        while len(nova_populacao) < TAMANHO_POPULACAO:
            # Seleção dos pais para crossover (baseado nos elites)
            pai1 = random.choice(elites)
            pai2 = random.choice(elites)
            
            # Cruzamento
            novo_genoma = self.crossover(pai1, pai2)
            
            # Mutação
            self.mutacao(novo_genoma)
            
            # Cria o novo agente
            novo_agente = Passaro(novo_genoma, cor=AZUL)
            nova_populacao.append(novo_agente)
            
        self.populacao = nova_populacao
        self.geracao += 1

    def registrar_estatisticas(self, agentes_avaliados):
        """Calcula e imprime estatísticas da geração."""
        fitnesses = [p.fitness for p in agentes_avaliados]
        fitness_max = max(fitnesses) if fitnesses else 0
        fitness_medio = sum(fitnesses) / len(fitnesses) if fitnesses else 0

        self.historico_fitness.append([self.geracao, fitness_max, fitness_medio])
        
        print(f"\n--- Geração {self.geracao} Concluída ---")
        print(f"Melhor Fitness: {fitness_max:.2f}")
        print(f"Fitness Médio: {fitness_medio:.2f}")
        print("-" * 30)

    def salvar_historico(self, nome_arquivo="historico_ag.csv"):
        """Salva o histórico de fitness em um arquivo CSV."""
        with open(nome_arquivo, 'w', newline='') as arquivo:
            escritor = csv.writer(arquivo)
            escritor.writerow(['Geracao', 'Melhor_Fitness', 'Fitness_Medio'])
            escritor.writerows(self.historico_fitness)
        print(f"\nDados de evolução salvos em {nome_arquivo}")    

# ====================================================================
# 4. LOOP PRINCIPAL DO AG
# ====================================================================

def main():
    """Loop de evolução principal e simulação visual."""
    ag = AlgoritmoGenetico()
    ag.inicializar_populacao()

    NUMERO_GERACOES = 100 # Número de gerações a simular

    for _ in range(NUMERO_GERACOES):
        # 1. Avaliação do Fitness (Simulação Headless)
        agentes_avaliados = ag.executar_geracao(ag.populacao)

        # 2. Estatísticas
        ag.registrar_estatisticas(agentes_avaliados)

        # 3. Seleção dos Elites
        elites = ag.selecao(agentes_avaliados)

        # 4. Geração da Nova População (Crossover + Mutação)
        ag.gerar_nova_populacao(elites)
        
        # Verifica se o melhor agente da geração atingiu um bom desempenho
        if ag.melhor_agente_geracao.fitness > 40000:
            print("Solução satisfatória encontrada. Interrompendo a evolução.")
            break

    # --- Simulação Visual do Melhor Agente (Após a Evolução) ---
    print("\n--- Exibindo o Melhor Agente Encontrado ---")
    
    # Prepara o melhor agente para a simulação visual
    melhor_genome = ag.melhor_agente_geracao.genome
    melhor_agente_visual = Passaro(melhor_genome, cor=VERMELHO) 
    simulacao_final = Jogo([melhor_agente_visual])

    # Loop de renderização
    visual_ativo = True
    while visual_ativo:
        for evento in pygame.event.get():
            if evento.type == pygame.QUIT:
                pygame.quit()
                sys.exit()

        # Executa um passo da simulação (com lógica de AG)
        if not simulacao_final.simular_passo(modo_visual=True):
             visual_ativo = False
             
        # Desenha na tela e atualiza
        simulacao_final.desenhar_simulacao()
        RELOGIO.tick(FPS)

    # Fim da Simulação
    texto_fim = FONTE.render(f"Melhor Agente (Fitness: {ag.melhor_agente_geracao.fitness:.2f})", True, PRETO)
    TELA.blit(texto_fim, (LARGURA_TELA // 2 - texto_fim.get_width() // 2, ALTURA_TELA // 2))
    pygame.display.update()
    pygame.time.wait(5000)
    pygame.quit()
    sys.exit()

if __name__ == "__main__":
    main()