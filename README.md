# Activation Tracker

## Make your own version

For Snowflake employees who want their own app and tables, separate from the shared team app. You need Snowhouse access (account `SFCOGSOPS-SNOWHOUSE_AWS_US_WEST_2`) with the `SALES_ENGINEER` role, a Snowhouse connection in the Snowflake CLI, and CoCo.

Open CoCo in an empty folder and paste these prompts in order. Wait for each one to finish before pasting the next.

### Prompt 1: Get the code

```
Clone https://github.com/sfc-gh-csheats/activation-tracker.git into this folder and give me a one-paragraph summary of what is in app/ and skill/.
```

### Prompt 2: Point it at your own schema

```
In the cloned activation-tracker repo, I want my own copy that does not touch the shared team app or its tables. Using my Snowhouse connection, create a schema called <YOUR_NAME>_ACTIVATION_TRACKER in the TEMP database. Then replace every reference to TEMP.CSHEATS_SALES_MONITORING (and the bare name CSHEATS_SALES_MONITORING) across app/ and skill/ with my new schema, including DB and SCHEMA in app/streamlit_app.py. In app/app.yml, set name to MY_ACTIVATION_TRACKER (upper case), database and schema to my new schema, and query_warehouse to a warehouse I can use. Show me a summary of what changed before moving on.
```

### Prompt 3: Create the tables

```
Run schema.sql from the repo against my new schema to create the AT_ tables and the AT_SKILL_STAGE and AT_DIAGRAM_UPLOADS stages, then list what was created to confirm. Use the SALES_ENGINEER role.
```

### Prompt 4: Deploy the app

```
Deploy the app in the app/ folder to Snowflake with `snow app deploy`, using any Snowflake CLI 3.x. If it reports missing fields, run `snow app setup --app-name=MY_ACTIVATION_TRACKER --dry-run` and fix app.yml. Give me the app URL when it is live.
```

### Prompt 5: Install the skill

```
Copy the skill/ folder from the repo into ~/.snowflake/cortex/skills/activation-tracker-team-v2/ (keep that folder name). Then confirm SKILL.md is in place.
```

### Prompt 6: Join and add your accounts

Open the app yourself. Choose **Who are you?** > **＋ Add a new person**, then enter your Snowflake username, name and email. After that, either use **＋ Add account** in the app, or paste:

```
Using the activation-tracker-team-v2 skill, add these customers to my tracker: <Customer A>, <Customer B>.
```

### Prompt 7: First refresh

```
Using the activation-tracker-team-v2 skill, refresh my team activation tracker.
```

The first run reads a year of Gong calls and emails per account, so it can take 30 to 90 minutes. Later runs only read the last 30 days. At the end, CoCo offers to create a weekday cloud automation.

### Notes

- The code uses the `SALES_ENGINEER` role. If you use a different role, ask CoCo to search for `SALES_ENGINEER` and adjust it.
- Keep the skill folder name `activation-tracker-team-v2`, because parts of the skill refer to it.
