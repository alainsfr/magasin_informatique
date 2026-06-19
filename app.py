from flask import Flask, render_template, request, redirect, url_for, session, flash
import pymysql
from datetime import datetime
from werkzeug.security import generate_password_hash, check_password_hash
import random
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
import os

app = Flask(__name__)
app.secret_key = 'une_cle_secrete_aleatoire'
app.config['UPLOAD_FOLDER'] = 'static'

# --- Configuration SMTP pour l'envoi de mails ---
SMTP_SERVER = "smtp.gmail.com"
SMTP_PORT = 587
SMTP_USER = "votre_email@gmail.com"  # À remplacer
SMTP_PASSWORD = "votre_mot_de_passe_application"  # À remplacer

def get_db_connection():
    return pymysql.connect(
        host='localhost',
        user='root',
        password='',
        database='magasin_informatique',
        cursorclass=pymysql.cursors.DictCursor
    )

def envoyer_mail_validation(destinataire, code):
    message = MIMEMultipart()
    message['From'] = SMTP_USER
    message['To'] = destinataire
    message['Subject'] = "Code de validation - Magasin Informatique"
    
    corps = f"Bonjour,\n\nVotre code de validation pour l'ouverture de votre compte est : {code}\n\nCordialement."
    message.attach(MIMEText(corps, 'plain'))
    
    try:
        server = smtplib.SMTP(SMTP_SERVER, SMTP_PORT)
        server.starttls()
        server.login(SMTP_USER, SMTP_PASSWORD)
        server.sendmail(SMTP_USER, destinataire, message.as_string())
        server.quit()
        return True
    except Exception as e:
        print(f"Erreur d'envoi d'email : {e}")
        return False

# --- ROUTES ---

@app.route('/')
def accueil():
    return render_template('accueil.html')

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        nom = request.form['nom']
        prenom = request.form['prenom']
        email = request.form['email']
        password = request.form['password']
        adresse = request.form.get('adresse', '')
        telephone = request.form.get('telephone', '')
        
        code_validation = str(random.randint(100000, 999999))
        
        session['temp_user'] = {
            'nom': nom,
            'prenom': prenom,
            'email': email,
            'password': generate_password_hash(password),
            'adresse': adresse,
            'telephone': telephone,
            'code': code_validation
        }
        
        if envoyer_mail_validation(email, code_validation):
            flash("Un e-mail contenant un code de validation vous a été envoyé.", "info")
        else:
            print(f"\n[TEST LOCAL] Code de validation pour {email} : {code_validation}\n")
            flash(f"[Simulateur] Code généré : {code_validation} (visible dans votre console)", "warning")
            
        return redirect(url_for('verify'))
        
    return render_template('register.html')

@app.route('/verify', methods=['GET', 'POST'])
def verify():
    if 'temp_user' not in session:
        return redirect(url_for('register'))
        
    if request.method == 'POST':
        code_saisi = request.form['code']
        temp_user = session['temp_user']
        
        if code_saisi == temp_user['code']:
            connection = get_db_connection()
            try:
                with connection.cursor() as cursor:
                    sql = """
                        INSERT INTO clients (nom, prenom, email, password, adresse, telephone) 
                        VALUES (%s, %s, %s, %s, %s, %s)
                    """
                    cursor.execute(sql, (
                        temp_user['nom'], 
                        temp_user['prenom'], 
                        temp_user['email'], 
                        temp_user['password'], 
                        temp_user['adresse'], 
                        temp_user['telephone']
                    ))
                    connection.commit()
                flash("Votre compte a été créé avec succès. Vous pouvez vous connecter.", "success")
                session.pop('temp_user', None)
                return redirect(url_for('login'))
            except pymysql.MySQLError as e:
                flash("Erreur lors de la création du compte (l'email est peut-être déjà utilisé).", "danger")
            finally:
                connection.close()
        else:
            flash("Code de validation incorrect.", "danger")
            
    return render_template('verify.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form['email']
        password = request.form['password']
        
        if email == 'admin@magasin.com' and password == 'admin123':
            session['user_id'] = 'admin'
            session['nom'] = 'Administrateur'
            session['role'] = 'admin'
            return redirect(url_for('admin'))
        
        connection = get_db_connection()
        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT * FROM clients WHERE email = %s", (email,))
                client = cursor.fetchone()
                
                if client and check_password_hash(client['password'], password):
                    session['user_id'] = client['id']
                    session['nom'] = client['nom']
                    session['prenom'] = client['prenom']
                    session['role'] = 'client'
                    return redirect(url_for('produits'))
                else:
                    flash("Identifiants incorrects ou compte non existant.", "danger")
        finally:
            connection.close()
            
    return render_template('login.html')

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('accueil'))

@app.route('/produits')
def produits():
    connection = get_db_connection()
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT * FROM produits")
            liste_produits = cursor.fetchall()
    finally:
        connection.close()
    return render_template('produits.html', produits=liste_produits)

@app.route('/ajouter_panier/<int:produit_id>', methods=['POST'])
def ajouter_panier(produit_id):
    quantite = int(request.form.get('quantite', 1))
    
    if 'panier' not in session:
        session['panier'] = {}
        
    panier = session['panier']
    prod_id_str = str(produit_id)
    
    if prod_id_str in panier:
        panier[prod_id_str] += quantite
    else:
        panier[prod_id_str] = quantite
        
    session['panier'] = panier
    flash("Produit ajouté au panier.", "success")
    return redirect(url_for('produits'))

@app.route('/commander', methods=['GET', 'POST'])
def commander():
    if 'user_id' not in session or session.get('role') != 'client':
        flash("Veuillez vous connecter en tant que client pour passer une commande.", "warning")
        return redirect(url_for('login'))
        
    panier = session.get('panier', {})
    if not panier:
        flash("Votre panier est vide.", "info")
        return redirect(url_for('produits'))
        
    connection = get_db_connection()
    items_panier = []
    total = 0
    
    try:
        with connection.cursor() as cursor:
            for prod_id, quantite in panier.items():
                cursor.execute("SELECT * FROM produits WHERE id = %s", (int(prod_id),))
                produit = cursor.fetchone()
                if produit:
                    subtotal = produit['prix'] * quantite
                    total += subtotal
                    items_panier.append({
                        'id': produit['id'],
                        'nom': produit['nom'],
                        'prix': produit['prix'],
                        'quantite': quantite,
                        'subtotal': subtotal
                    })
                    
        if request.method == 'POST':
            with connection.cursor() as cursor:
                sql_commande = "INSERT INTO commandes (id_client, date_commande, total, statut) VALUES (%s, %s, %s, %s)"
                cursor.execute(sql_commande, (session['user_id'], datetime.now().date(), total, 'En attente'))
                commande_id = cursor.lastrowid
                
                for item in items_panier:
                    sql_details = """
                        INSERT INTO details_commandes (id_commande, id_produit, quantite, prix_unitaire) 
                        VALUES (%s, %s, %s, %s)
                    """
                    cursor.execute(sql_details, (commande_id, item['id'], item['quantite'], item['prix']))
                    cursor.execute("UPDATE produits SET stock = stock - %s WHERE id = %s", (item['quantite'], item['id']))
                
                connection.commit()
                session.pop('panier', None)
                flash("Votre commande a été enregistrée avec succès !", "success")
                return redirect(url_for('client_space'))
                
    except Exception as e:
        connection.rollback()
        flash("Une erreur est survenue lors de la commande.", "danger")
        print(e)
    finally:
        connection.close()
        
    return render_template('commander.html', items=items_panier, total=total)

@app.route('/client')
def client_space():
    if 'user_id' not in session or session.get('role') != 'client':
        return redirect(url_for('login'))
        
    connection = get_db_connection()
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT * FROM commandes WHERE id_client = %s ORDER BY id DESC", (session['user_id'],))
            commandes = cursor.fetchall()
    finally:
        connection.close()
        
    return render_template('client.html', commandes=commandes)

@app.route('/admin', methods=['GET', 'POST'])
def admin():
    if 'user_id' not in session or session.get('role') != 'admin':
        return redirect(url_for('login'))
        
    connection = get_db_connection()
    try:
        with connection.cursor() as cursor:
            if request.method == 'POST':
                commande_id = request.form.get('commande_id')
                nouveau_statut = request.form.get('statut')
                cursor.execute("UPDATE commandes SET statut = %s WHERE id = %s", (nouveau_statut, commande_id))
                connection.commit()
                flash("Statut de la commande mis à jour.", "success")
            
            cursor.execute("SELECT id, nom, prenom, email FROM clients")
            clients = cursor.fetchall()
            
            sql = """
                SELECT c.id, c.date_commande, c.total, c.statut, cl.nom, cl.prenom 
                FROM commandes c 
                JOIN clients cl ON c.id_client = cl.id 
                ORDER BY c.id DESC
            """
            cursor.execute(sql)
            commandes = cursor.fetchall()
    finally:
        connection.close()
        
    return render_template('admin.html', commandes=commandes, clients=clients)

@app.route('/admin/ajouter_produit', methods=['POST'])
def admin_ajouter_produit():
    if 'user_id' not in session or session.get('role') != 'admin':
        return redirect(url_for('login'))
        
    nom = request.form['nom']
    description = request.form['description']
    prix = float(request.form['prix'])
    stock = int(request.form['stock'])
    
    file = request.files.get('image')
    filename = 'default.jpg'
    if file and file.filename != '':
        filename = file.filename
        file.save(os.path.join(app.config['UPLOAD_FOLDER'], filename))
        
    connection = get_db_connection()
    try:
        with connection.cursor() as cursor:
            sql = "INSERT INTO produits (nom, description, prix, stock, image) VALUES (%s, %s, %s, %s, %s)"
            cursor.execute(sql, (nom, description, prix, stock, filename))
            connection.commit()
            flash("Nouveau produit ajouté avec succès !", "success")
    except Exception as e:
        flash("Erreur lors de l'ajout du produit.", "danger")
    finally:
        connection.close()
        
    return redirect(url_for('admin'))

@app.route('/admin/modifier_password', methods=['POST'])
def admin_modifier_password():
    if 'user_id' not in session or session.get('role') != 'admin':
        return redirect(url_for('login'))
        
    client_id = request.form['client_id']
    nouveau_pass = request.form['nouveau_password']
    
    if not nouveau_pass:
        flash("Le mot de passe ne peut pas être vide.", "danger")
        return redirect(url_for('admin'))
        
    hashed_pass = generate_password_hash(nouveau_pass)
    
    connection = get_db_connection()
    try:
        with connection.cursor() as cursor:
            sql = "UPDATE clients SET password = %s WHERE id = %s"
            cursor.execute(sql, (hashed_pass, client_id))
            connection.commit()
            flash("Mot de passe du client mis à jour avec succès !", "success")
    except Exception as e:
        flash("Erreur lors de la modification du mot de passe.", "danger")
    finally:
        connection.close()
        
    return redirect(url_for('admin'))

if __name__ == '__main__':
    app.run(debug=True)