import requests
from bs4 import BeautifulSoup
import math
import json
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor, as_completed
from playwright.sync_api import sync_playwright
from urllib.parse import urljoin

#--- Funciones comunes para todos los cursos --------------------------------------------------------#

# Función para obtener el contenido HTML de una página manteniendo la conexión en varias solicitudes
def get_soup_session(url, session):

    try:
        response = session.get(url)
        response.raise_for_status()  # Lanza una excepción si la respuesta contiene un error HTTP
        return BeautifulSoup(response.content, 'html.parser')
    except requests.exceptions.TooManyRedirects:
        print(f"Demasiadas redirecciones para la URL: {url}")
        return None
    except requests.exceptions.RequestException as e:
        print(f"Error al obtener la URL: {url} - {e}")
        return None

# Función para obtener el contenido HTML de una página sin mantener la conexión
def get_soup(url):
    response = requests.get(url)
    return BeautifulSoup(response.text, 'html.parser')

def crear_json(cursos):
    # Agrega un id a cada curso
    for i, curso in enumerate(cursos, start=1):
        curso_con_id = OrderedDict([('id', i)] + list(curso.items()))
        cursos[i-1] = curso_con_id
    
    # Guarda los cursos en un archivo JSON
    # En caso de que el archivo ya exista, se sobreescribe
    with open('static/cursos.json', 'w') as f:
        json.dump(cursos, f, indent=4, ensure_ascii=False)

#---------------------------------------------------------------------------------------------------#

#--- UTN FRBA ---------------------------------------------------------------------------------------#

# Función para obtener el número total de páginas
def get_cantidad_paginas(soup):
    #Obtengo la información de la cantidad total de cursos y cuántos se muestran por página
    li_items = soup.find_all('li', class_='page-item')

    if li_items:
        ultimo_li = li_items[-1]
        paginas_info = ultimo_li.find('a').text.strip()
    
    # Obtiene una cadena de la forma x-xx | xxx, que indica el rango de la cantidad de cursos que se muestra por página y la cantidad de cursos en total
    # Dividir la cadena en dos partes en el " | "
    partes = paginas_info.split(" | ")

    # La primera parte es "x-xx", y la segunda parte es "xxx"
    cursos_por_pagina = partes[0].split("-")[1]  # Divide "x-xx" en "1" y "xx", y toma "xx"
    total_cursos = partes[1]  # Toma la segunda parte xxx

    # Convierte las cadenas a números
    cursos_por_pagina = int(cursos_por_pagina)
    total_cursos = int(total_cursos)
        
    return math.ceil(total_cursos/cursos_por_pagina)

# Función para obtener la descripción de un curso
def get_curso_precio(url, session):
    soup = get_soup_session(url, session)

    # Si no encuentra la página, devuelve None
    if soup is None:
        return None
    
    # Dentro de la etiqueta script, se encuentra un json con el precio, tanto en USD como en ARS
    script_prices = soup.find('script', id='commercial-definition')
    if script_prices:
        script_prices_str = script_prices.string
        data = json.loads(script_prices_str)
        for price in data['prices']:
            if price['currency'] == 'ARS':
                return price['amount']
    # Si no aparece el precio, devulve None
    return None

# Función para buscar los cursos por página
def get_cursos_por_pagina(soup, base_url, nombre_universidad, session):
    cursos_elements = soup.find_all('div', class_='card-offer') # Cada curso está adentro de un div con clase 'card-offer'
    cursos = []

    for element in cursos_elements:
        name = element.find('p', {'class': 'card-title'}).text.strip()
        link = base_url + element.find('a')['href']
        start_date_meta = element.find('meta', itemprop='startDate')
        if start_date_meta:
            start_date = start_date_meta['content']
        else:
            start_date = None

        # Obtener la descripción del curso accediendo a la página individual del curso
        price = get_curso_precio(link, session)

        cursos.append({
            "name": name,
            "university": nombre_universidad,
            "modalidad": "virtual", # Todos los cursos son virtuales
            "start_date": start_date,
            "price": price,
            "link": link,
        })
    
    return cursos

# Función principal para el scraping de UTB FRBA
def scrapear_cursos_FRBA(base_url, base_url_cursos, nombre_universidad):
    cursos = []

    # Mantiene una conexión persistente con el servidor en vez de abrir y cerrar una conexión para cada solicitud
    with requests.Session() as session:
        soup = get_soup_session(base_url_cursos, session)
        cantidad_paginas = get_cantidad_paginas(soup)
    
        # Uso ThreadPoolExecutor para realizar múltiples solicitudes en paralelo
        # max_workers=10 indica que se realizarán 10 solicitudes en paralelo
        with ThreadPoolExecutor(max_workers=10) as executor:
            futures = []
            for i in range(cantidad_paginas + 1):
                url = base_url_cursos + f"?from={i}"
                futures.append(executor.submit(get_soup_session, url, session))
            
            for future in as_completed(futures):
                soup_por_pagina = future.result()
                cursos_por_pagina = get_cursos_por_pagina(soup_por_pagina, base_url, nombre_universidad, session)
                cursos.extend(cursos_por_pagina)

    return cursos

#---------------------------------------------------------------------------------------------------#

#--- UTN FRLP --------------------------------------------------------------------------------------#

def scrapear_cursos_FRLP(base_url, base_url_cursos, nombre_universidad):
    cursos = []
    soup = get_soup(base_url_cursos)

    # Recupero la lista de cursos
    lista_cursos = soup.find_all('div', class_='posgrados-home-listado views-row')

    for curso in lista_cursos:

        # Dentro de la etiqueta h3 se encuentra el nombre del curso y el link
        h3_tag = curso.find('h3')
        name = h3_tag.text.strip()
        link = base_url + h3_tag.find('a')['href']

        # Dentro de la etiqueta div se encuentran 3 <p>, siendo en la segunda etiqueta donde está la descripción del curso
        # div_description = curso.find('div', class_='field field--name-field-curso-resumen field--type-text-long field--label-hidden field--item')
        # p_tag = div_description.find_all('p')
        # description = p_tag[1].text.strip()

        # Busco la fecha de inicio
        field_item_div = curso.find('div', class_='field--name-field-curso-horario')
        if field_item_div:
            text = field_item_div.get_text()
            if text:
                # El texto de la fecha de inicio está en el siguiente nodo de texto
                start_date = text.split("Fecha de inicio:")[1].strip()
            else:
                start_date = None
        else:
            start_date = None

        # Busco la modalidad y arancel del curso
        modalidad_div = curso.find('div', class_='field--name-field-curso-duracion')
        if modalidad_div:
            text = modalidad_div.get_text()
            
            if text:
                # Obtengo la modalidad del curso
                # Dividir el texto en dos partes usando "Modalidad:" como separador
                partes = text.split("Modalidad:")
                # Tomar la segunda parte y obtengo la modalidad
                if len(partes) > 1:
                    modalidad = partes[1].split('.')[0].strip().lower() # Tomar la primera oración después de "Modalidad:"
                    modalidad = modalidad.split('\n')[0].strip() # Elimina lo que sigue después del tipo de modalidad
                else:
                    modalidad = None
                
                # Obtengo el precio del curso
                partes = text.split("Aranceles:")

                if len(partes) > 1:
                    price = partes[1].split('.')[0].strip().lower()
                    price = price.split('\n')[0].strip()
                else:
                    price = None

            else:
                modalidad = None
                price = None
        else:
            modalidad = None
            price = None

        cursos.append({
            "name": name,
            "university": nombre_universidad,
            "start_date": start_date,
            "modalidad": modalidad,
            "price:" : price,
            "link": link
        })

    return cursos

#---------------------------------------------------------------------------------------------------#

#--- UTN FRCU --------------------------------------------------------------------------------------#

def scrapear_cursos_FRCU(base_url_cursos, nombre_universidad):
    cursos = []

    # Mantiene una conexión persistente con el servidor en vez de abrir y cerrar una conexión para cada solicitud
    with requests.Session() as session:
        soup = get_soup_session(base_url_cursos, session)
        lista_cursos = soup.find_all('li', class_='product')

        # Uso ThreadPoolExecutor para realizar múltiples solicitudes en paralelo
        # max_workers=10 indica que se realizarán 10 solicitudes en paralelo
        with ThreadPoolExecutor(max_workers=10) as executor:
            futures = []
            for curso in lista_cursos:
                name = curso.find('h2').text.strip()
                link = curso.find('a')['href']
                price = curso.find('bdi').text.replace("$", "").strip()
                future = executor.submit(get_curso_fecha_FRCU, link)
                futures.append((name, link, future))

            for name, link, future in futures:
                start_date = future.result()
                cursos.append({
                    "name": name,
                    "university": nombre_universidad,
                    "start_date": start_date,
                    "link": link,
                    "modalidad": "virtual", # Todos los cursos son virtuales
                    "price": price
                })

            return cursos

def get_curso_fecha_FRCU(url):
    soup = get_soup(url)
    curso_fecha = soup.find('div', class_='et_pb_blurb_description').text.strip()
    return curso_fecha

#---------------------------------------------------------------------------------------------------#

#--- UTN FRA --------------------------------------------------------------------------------------#

def scrapear_cursos_FRA(base_url_cursos, nombre_universidad):
    cursos = []
    soup = get_soup(base_url_cursos)

    # Recupero la lista de cursos
    lista_cursos = soup.find_all('div', class_='vc_grid-item')

    for curso in lista_cursos:
        a_tag = curso.find('a')  # Selecciona el primer enlace dentro del div de curso
        if a_tag:
            name = a_tag['title']
            link = a_tag['href']
        
            info = scrapear_info_FRA(link)
        
            curso_aux ={
                "name": formatear_nombre_curso(name),
                "university": nombre_universidad,
                "link": link
            }
            if info:
                curso_aux.update(info)
            
            cursos.append(curso_aux)

    # Verificar si se recuperaron cursos
    if not cursos:
        print(f"No se encontraron cursos para {nombre_universidad}. Verifica los selectores.")

    return cursos

def scrapear_info_FRA(url):
    # Obtener el contenido HTML de la página
    soup = get_soup(url)
    
    info = soup.find('div', class_='wpb_text_column wpb_content_element')
    if info:
        # Extraer el texto completo del contenedor
        text = info.get_text(separator=' ').strip()
        
        # Inicializar variables
        fecha_inicio = None
        modalidad = None
        aranceles = None

        # Buscar y extraer la fecha de inicio
        if "FECHA DE INICIO:" in text:
            fecha_inicio = text.split("FECHA DE INICIO:")[1].split('.')[0].strip()
            fecha_inicio = fecha_inicio.split('\n')[0].strip()
        
        # Buscar y extraer la modalidad
        if "MODALIDAD:" in text:
            modalidad = text.split("MODALIDAD:")[1].split('.')[0].strip().lower()
            modalidad = modalidad.split('\n')[0].strip()
        
        # Buscar y extraer los aranceles
        if "ARANCELES:" in text:
            aranceles = text.split("ARANCELES:")[1].replace("-", "").replace("\n", "").strip().lower()
        
        return {
            "start_date": fecha_inicio,
            "modalidad": modalidad,
            "price": aranceles
        }
    else:
        return None

#--- UTN FRGP --------------------------------------------------------------------------------------#

def obtener_htmls_dinamicos(url):
    all_htmls = []

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page()
        page.goto(url)
        page.wait_for_timeout(4000)

        # Detectar cantidad de páginas disponibles
        soup = BeautifulSoup(page.content(), 'html.parser')
        paginacion = soup.find("div", class_="flex items-center justify-center gap-4")
        botones = paginacion.find_all("button") if paginacion else []
        
        # Filtrar los botones numerados que representan las páginas
        botones_paginas = [btn for btn in botones if btn.text.strip().isdigit()]
        total_paginas = len(botones_paginas)

        for i in range(total_paginas):
            # Esperar a que se cargue el contenedor de cursos
            page.wait_for_selector(".cursos-cards.px-10.mx-auto.flex.flex-col.justify-between", timeout=8000)
            
            # Obtener HTML de la página actual
            html = page.content()
            all_htmls.append(html)

            # Si no estamos en la última página, clickeamos el botón "Siguiente"
            if i < total_paginas - 1:
                try:
                    siguiente_btn = page.locator("button:has-text('Siguiente')")
                    siguiente_btn.click()
                    page.wait_for_timeout(3000)
                except Exception as e:
                    break

        browser.close()

    return all_htmls

def obtener_info_curso(url_curso):
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page()
        page.goto(url_curso)

        try:
            page.wait_for_selector("div.grid.grid-cols-2.md\\:grid-cols-4.justify-space", timeout=10000)
            page.wait_for_selector("div.flex.flex-col.justify-center.items-center.w-full", timeout=10000)
        except:
            pass

        html = page.content()
        browser.close()

        soup = BeautifulSoup(html, 'html.parser')

        # Extraer título del curso
        titulo_div = soup.find("div", class_="relative flex bg-clip-border bg-white text-gray-700 shadow-md w-full flex-col rounded-none sm:rounded-xl sm:flex-row sm:max-w-[48rem] xl:translate-y-20 xl:translate-x-20")
        titulo = titulo_div.find("h4").text.strip() if titulo_div else None

        # Extraer inicio de clases y modalidad
        grid_div = soup.find("div", class_="grid grid-cols-2 md:grid-cols-4 justify-space")
        inicio_clases = modalidad = None
        if grid_div:
            divs = grid_div.find_all("div", class_=["flex flex-col text-center", "flex flex-col text-center justify-center"])
            for div in divs:
                h6_tags = div.find_all("h6")
                if len(h6_tags) >= 2:
                    label = h6_tags[0].text.strip().lower()
                    value = h6_tags[1].text.strip()
                    if "inicio de clases" in label:
                        inicio_clases = value
                    elif "modalidad" in label:
                        modalidad = value

        # Extraer valor
        valor_div = soup.find("div", class_="flex flex-col justify-center items-center w-full")
        valor = None
        if valor_div:
            valor_text = valor_div.find("p", string=lambda text: text and "Total:" in text)
            if valor_text:
                valor = valor_text.text.strip()

        json = {
            "name": titulo,
            "university": "UTN FRGP",
            "start_date": inicio_clases,
            "link": url_curso,
            "modalidad": modalidad,
            "price": valor,
        }
        
        return json
        
def scrapear_cursos_FRGP(base_url_cursos, **kwargs):
    htmls = obtener_htmls_dinamicos(base_url_cursos)
    resultados = []
    hrefs_set = set()

    for html in htmls:
        soup = BeautifulSoup(html, 'html.parser')
        cursos_encontrados = soup.find_all('a', href=lambda x: x and x.startswith('/cursos/'))
        for curso in cursos_encontrados:
            hrefs_set.add(curso['href'])
    
    for href in hrefs_set:
        url_curso = urljoin(base_url_cursos, href)
        info = obtener_info_curso(url_curso)
        resultados.append(info)
        
    return resultados
#---------------------------------------------------------------------------------------------------#

def formatear_nombre_curso(nombre_curso):
    # Lista de palabras que no deben ir en mayúsculas (excepto al inicio o después de un guion)
    excepciones = ["de", "la", "el", "en", "como", "y", "a", "por", "para", "con", "del", "al", "o", "u", "e"]

    # Convertir todo el nombre del curso a minúsculas primero
    nombre_curso = nombre_curso.lower()

    # Dividir el texto por guiones si existen
    partes = nombre_curso.split(" - ")

    # Formatear cada parte del texto
    partes_formateadas = []
    for parte in partes:
        palabras = parte.split()
        palabras_formateadas = []
        for i, palabra in enumerate(palabras):
            # Capitalizar si no está en las excepciones, o si es la primera palabra
            if i == 0 or palabra not in excepciones:
                palabras_formateadas.append(palabra.capitalize())
            else:
                palabras_formateadas.append(palabra)
        partes_formateadas.append(' '.join(palabras_formateadas))

    # Unir las partes de nuevo con guiones
    nombre_formateado = " – ".join(partes_formateadas)
    
    return nombre_formateado


#--- UTN FRMDP -------------------------------------------------------------------------------------#

def scrapear_cursos_FRMDP(base_url_cursos, nombre_universidad):
    cursos = []

    for url in base_url_cursos:
        soup = get_soup(url)
        if not soup:
            continue

        #  Busca todos los contenedores de cursos dentro del HTML
        lista_cursos = soup.find_all('div', class_='premium-blog-post-outer-container')

        futures = []
        # Ejecuta en paralelo las solicitudes a cada curso individual
        with ThreadPoolExecutor(max_workers=10) as executor:
            for curso in lista_cursos:
                name = curso.find('h2').text.strip()
                link = curso.find('a')['href']
                future = executor.submit(get_curso_info_FRMDP, link)
                futures.append((name, link, future))

            for name, link, future in futures:
                start_date, price, modalidad = future.result()
                cursos.append({
                    "name": name,
                    "university": nombre_universidad,
                    "start_date": start_date,
                    "link": link,
                    "modalidad": modalidad,
                    "price": price,
                })

    return cursos


def get_curso_info_FRMDP(url):
    soup = get_soup(url)

    # Inicializa variables como None por si no se encuentran
    start_date = None
    price = None
    modalidad = None

    # Busca la lista con los ítems de información (íconos y textos)
    info = soup.find('ul', class_='elementor-icon-list-items')
    if info:
        items = info.find_all('li', class_='elementor-icon-list-item')
        for item in items:
            text = item.get_text(strip=True)

            if "Fecha de inicio" in text:
                start_date = text.replace("Fecha de inicio:", "").strip()

            elif "Costo total" in text:
                price = text.replace("Costo total:", "").replace("$", "").strip()
                
            elif "Costo" in text:
                price = text.replace("Costo:", "").replace("$", "").strip()

            elif "Modalidad" in text:
                modalidad = text.replace("Modalidad:", "").strip()

    return start_date, price, modalidad


#---------------------------------------------------------------------------------------------------#

#--- UTN FRCh ---------------------------------------------------------------------------------------#

# Función para obtener el número total de páginas
def get_cantidad_paginas(soup):
    #Obtengo la información de la cantidad total de cursos y cuántos se muestran por página
    li_items = soup.find_all('li', class_='page-item')

    if li_items:
        ultimo_li = li_items[-1]
        paginas_info = ultimo_li.find('a').text.strip()
    
    # Obtiene una cadena de la forma x-xx | xxx, que indica el rango de la cantidad de cursos que se muestra por página y la cantidad de cursos en total
    # Dividir la cadena en dos partes en el " | "
    partes = paginas_info.split(" | ")

    # La primera parte es "x-xx", y la segunda parte es "xxx"
    cursos_por_pagina = partes[0].split("-")[1]  # Divide "x-xx" en "1" y "xx", y toma "xx"
    total_cursos = partes[1]  # Toma la segunda parte xxx

    # Convierte las cadenas a números
    cursos_por_pagina = int(cursos_por_pagina)
    total_cursos = int(total_cursos)
        
    return math.ceil(total_cursos/cursos_por_pagina)

# Función para obtener la descripción de un curso
def get_curso_precio(url, session):
    soup = get_soup_session(url, session)

    # Si no encuentra la página, devuelve None
    if soup is None:
        return None
    
    # Dentro de la etiqueta script, se encuentra un json con el precio, tanto en USD como en ARS
    script_prices = soup.find('script', id='commercial-definition')
    if script_prices:
        script_prices_str = script_prices.string
        data = json.loads(script_prices_str)
        for price in data['prices']:
            # El json tambien incluye los precios de las matriculas
            if price['currency'] == 'ARS' and price['label'] == 'valor':
                return price['amount']
    # Si no aparece el precio, devulve None
    return None

# Función para buscar los cursos por página
def get_cursos_por_pagina(soup, base_url, nombre_universidad, session):
    cursos_elements = soup.find_all('div', class_='card-offer') # Cada curso está adentro de un div con clase 'card-offer'
    cursos = []

    for element in cursos_elements:
        name = element.find('p', {'class': 'card-title'}).text.strip()
        link = base_url + element.find('a')['href']
        start_date_meta = element.find('meta', itemprop='startDate')
        if start_date_meta:
            start_date = start_date_meta['content']
        else:
            start_date = None

        # Obtener la descripción del curso accediendo a la página individual del curso
        price = get_curso_precio(link, session)

        cursos.append({
            "name": name,
            "university": nombre_universidad,
            "modalidad": "virtual", # Todos los cursos son virtuales
            "start_date": start_date,
            "price": price,
            "link": link,
        })
    
    return cursos

# Función principal para el scraping de UTB FRCh
def scrapear_cursos_FRCH(base_url, base_url_cursos, nombre_universidad):
    cursos = []

    # Mantiene una conexión persistente con el servidor en vez de abrir y cerrar una conexión para cada solicitud
    with requests.Session() as session:
        soup = get_soup_session(base_url_cursos, session)
        cantidad_paginas = get_cantidad_paginas(soup)
    
        # Uso ThreadPoolExecutor para realizar múltiples solicitudes en paralelo
        # max_workers=10 indica que se realizarán 10 solicitudes en paralelo
        with ThreadPoolExecutor(max_workers=10) as executor:
            futures = []
            for i in range(cantidad_paginas + 1):
                url = base_url_cursos + f"?from={i}"
                futures.append(executor.submit(get_soup_session, url, session))
            
            for future in as_completed(futures):
                soup_por_pagina = future.result()
                cursos_por_pagina = get_cursos_por_pagina(soup_por_pagina, base_url, nombre_universidad, session)
                cursos.extend(cursos_por_pagina)

    return cursos


#---------------------------------------------------------------------------------------------------#


#----------------------------------------UTN-HAEDO-----------------------------------------------------#
def scrapear_cursos_FRH(base_url_cursos, nombre_universidad):
    response = requests.get(base_url_cursos)
    response.raise_for_status()
    soup = BeautifulSoup(response.text, "html.parser")
    cursos = []

    # Buscar todos los enlaces que contienen imágenes (estos llevan al detalle del curso)
    enlaces_curso = soup.find_all("a", href=True)
    
    for enlace in enlaces_curso:
        #el enlace contenga una imagen (es un curso)
        if enlace.find("img"):
            url_curso = urljoin(base_url_cursos, enlace["href"])

            # Buscar el título <h5> cercano
            titulo = enlace.find_next("h5", class_="elementor-heading-title elementor-size-default")
            if not titulo:
                continue  # Si no hay título, lo ignoramos

            nombre = titulo.get_text(strip=True)

            # Buscar descripción, si existe
            parrafo = titulo.find_next_sibling("p")
            descripcion = parrafo.get_text(strip=True) if parrafo else None

            cursos.append({
                "name": nombre,
                "university": nombre_universidad,
                "start_date": None,
                "modalidad": None,
                "price": None,
                "link": url_curso,
                "description": descripcion
            })

    return cursos
#---------------------------------------------------------------------------------------------------#


#---- UTN FRSF  -------------------------------------------------------------------------------------#

def scrapear_info_FRSF(url):
    try:
        soup = get_soup(url)
        if not soup: return None, None
        
        start_date = modalidad = None
        strong_tags = soup.find_all('strong')
        
        for tag in strong_tags:
            tag_text = tag.get_text(strip=True).lower()

            # Busco los datos en el párrafo padre en las etiquetas en negritas
            parent_p = tag.find_parent('p')
            if parent_p:
                full_text = parent_p.get_text(" ", strip=True)
                
                if 'modalidad' in tag_text:
                    modalidad = full_text.replace(tag.get_text(strip=True), '').strip().lower()
                elif 'fecha de inicio' in tag_text:
                    start_date = full_text.replace(tag.get_text(strip=True), '').strip()
        
        return start_date, modalidad

    except Exception as e:
        print(f"  [ERROR] Ocurrió una excepción procesando {url}: {e}")
        return None, None


def scrapear_cursos_FRSF(base_url_cursos, nombre_universidad, **kwargs):
    if isinstance(base_url_cursos, list):
        base_url_cursos = base_url_cursos[0]

    cursos_finales = []
    
    cursos_a_procesar = []
    current_page = 1
    while True:
        url_pagina = f"{base_url_cursos}&page={current_page}"
        
        soup = get_soup(url_pagina)
        if not soup: break

        cursos_en_pagina = soup.select('div.product-layout')
        if not cursos_en_pagina:
            break
        
        for curso in cursos_en_pagina:
            caption = curso.find('div', class_='caption')
            price_tag = curso.find('p', class_='price')

            if caption and caption.find('h4') and caption.find('h4').find('a'):
                a_tag = caption.find('h4').find('a')
                name = a_tag.get_text(strip=True)
                link = a_tag['href']
                
                price = None
                if price_tag:
                    price_text = price_tag.get_text(strip=True)
                    price = price_text.replace('$', '').replace(',', '').split('.')[0]
                
                modalidad_preliminar = None
                description_tag = caption.find('p') 
                if description_tag:
                    description_text = description_tag.get_text().lower()
                    if "distancia" in description_text:
                        modalidad_preliminar = "a distancia"
                    elif "presencial" in description_text:
                        modalidad_preliminar = "presencial"
                    elif "online" in description_text:
                        modalidad_preliminar = "online"
                
                cursos_a_procesar.append({'name': name, 'link': link, 'price': price, 'modalidad': modalidad_preliminar})
        
        current_page += 1

    # Inicia el procesamiento de los cursos en paralelo 
    with ThreadPoolExecutor(max_workers=10) as executor:
        future_to_curso = {executor.submit(scrapear_info_FRSF, curso['link']): curso for curso in cursos_a_procesar}
        
        for future in as_completed(future_to_curso):
            curso_base = future_to_curso[future]
            try:
                # Obtenemos los detalles de la página interna 
                detailed_start_date, detailed_modalidad = future.result()
                
                # Usamos la modalidad de la página de detalle si existe, si no, la de la lista
                final_modalidad = detailed_modalidad if detailed_modalidad else curso_base['modalidad']
                
                cursos_finales.append({
                    "name": formatear_nombre_curso(curso_base['name']),
                    "university": nombre_universidad,
                    "start_date": detailed_start_date,
                    "modalidad": final_modalidad,
                    "price": curso_base['price'],
                    "link": curso_base['link']
                })
            except Exception as e:
                print(f"  [ERROR] Falló el procesamiento final para {curso_base['link']}: {e}")

    return cursos_finales

#---------------------------------------------------------------------------------------------------#

#--- Función principal -----------------------------------------------------------------------------#

# Diccionario con la información de las universidades y sus respectivas funciones
universidades = [
    {
        "nombre": "UTN FRLP",
        "funcion_principal": scrapear_cursos_FRLP,
        "parametros": {
            "base_url": "https://www.frlp.utn.edu.ar",
            "base_url_cursos": "https://www.frlp.utn.edu.ar/cursos-capacitacion",
            "nombre_universidad": "UTN FRLP"
        }
    },
    {
        "nombre": "UTN FRBA",
        "funcion_principal": scrapear_cursos_FRBA,
        "parametros": {
            "base_url": "https://sceu.frba.utn.edu.ar",
            "base_url_cursos": "https://sceu.frba.utn.edu.ar/e-learning/listado/Tipo[curso]",
            "nombre_universidad": "UTN FRBA"
        }
    },
    {
        "nombre": "UTN FRCU",
        "funcion_principal": scrapear_cursos_FRCU,
        "parametros": {
            "base_url_cursos": "https://elearning.frcu.utn.edu.ar/?post_type=product",
            "nombre_universidad": "UTN FRCU"
        }        
    },
    {
        "nombre": "UTN FRA",
        "funcion_principal": scrapear_cursos_FRA,
        "parametros": {
            "base_url_cursos": "https://extensionfra.com.ar/cursos/",
            "nombre_universidad": "UTN FRA"
        }        
    },
        {
        "nombre": "UTN FRGP",
        "funcion_principal": scrapear_cursos_FRGP,
        "parametros": {
            "base_url_cursos": "https://extension.frgp.utn.edu.ar/",
            "nombre_universidad": "UTN FRGP"
        }        
    },
    {
	        "nombre": "UTN FRMDP",
	        "funcion_principal": scrapear_cursos_FRMDP,
	        "parametros": {
            "base_url_cursos": [
                "https://mdp.utn.edu.ar/cursos/",
                "https://mdp.utn.edu.ar/talleres/"],
            "nombre_universidad": "UTN FRMDP"
        }        
	},
        {
        "nombre": "UTN FRH",
        "funcion_principal": scrapear_cursos_FRH,
        "parametros": {
            "base_url_cursos": "https://frh.utn.edu.ar/cursos/",
            "nombre_universidad": "UTN FRH"
        }
    },
    {
        "nombre": "UTN FRCH",
        "funcion_principal": scrapear_cursos_FRCH,
        "parametros": {
            "base_url": "https://frch.utn.centrodeelearning.com/",
            "base_url_cursos": "https://frch.utn.centrodeelearning.com/listado",
            "nombre_universidad": "UTN FRCH"
        }
    },
    {
    "nombre": "UTN FRSF",
    "funcion_principal": scrapear_cursos_FRSF,
    "parametros": {
        "base_url": "https://www.frsf.utn.edu.ar",
        "base_url_cursos": [
            "https://capacitacion.frsf.utn.edu.ar/index.php?route=product/category&path=101"
        ],
        "nombre_universidad": "UTN FRSF"
        }        
    }
]

def export ():
    todos_los_cursos = []
    
    for universidad in universidades:
        print(f"Scrapeando cursos de {universidad['nombre']}...")
        cursos = universidad['funcion_principal'](**universidad['parametros'])
        todos_los_cursos.extend(cursos)


    crear_json(todos_los_cursos)

export()
