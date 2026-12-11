# Backend system

**Owner:** Umama Qasim  
**System:** Overhead Line Alarm Classification System (OACS), contract Q115388, Tuen Ma Line and Tung Chung Line

Run the system locally and on premises before production.

The backend provides these functions:

- Web server
- Application server
- Database server
- Security module
- Data import and export module
- Dashboard and analytics backend module
- Database and network configuration management module
- API module

## Web server

Provide secure communication between the client and the application server. Propose the method and the technical protocol. The Engineer approves them.

## Application server

Provide secure communication between the web server and the database server. Propose the method and the technical protocol. The Engineer approves them.

### Security module

- Manage user identity, user credentials, and authorization rights. Support create, delete, and update.
- Authenticate access to the different applications and systems.

### Data import and export module

- Let the user import and export the data they need in common file formats.
- Design and develop an automatic script that exports the data and the video files from the data source.

### Dashboard and analytics backend module

- Let the user build reports, charts, and the dashboard, and run statistical analysis on the predefined combination of fields in the OACS datasets. Provide filtering and sorting. Propose the method. The Engineer approves it.
- Let the user run statistical inference that suggests the probability of the false-alarm rate, in order to reduce false alarms. Propose the method. The Engineer approves it.
- Charts and the dashboard are ready within 5 seconds of a user click, unless the Engineer approves another target.
- Propose how the servers will carry the visualizations. That proposal can include expanding the existing server or hosting a new server for the visualizations, so the infrastructure can carry the system design. The Engineer approves the method.
- Provide the licence subscriptions and the platform needed to develop and maintain the dashboard until the end of the Defects Liability Period.

### Database and network configuration management module

- System configuration, including database configuration, proxy settings, and route settings.
- Parameter settings, including global variables, layout, and colour.
- Keep system logs for 180 days, and housekeep them automatically.
- Document system parameters and configuration, and keep that document up to date.

### API module

- Provide the predefined combination of fields from the OACS datasets to the user through the API. Propose the method. The Engineer approves it.
- Support retrieve, create, update, and delete for several interfaces at the same time. Use GET, POST, PUT, PATCH, and DELETE. The Employer's Engineer approves the protocol.
- Prohibit frequent API calls, so the platform is protected from that class of attack.
- Decide whether each API call succeeded or failed, and handle that response.
- Require an API credential to authorize the request in each API session.
- Re-authenticate the API session on each API call.
- End a long session when it exceeds the maximum run time. The example in the specification is 60 minutes. Agree the limit with the Engineer.
- End an idle session after a period of inactivity. The example in the specification is 30 minutes. Agree the limit with the Engineer.

## Database server

- Store, update, and back up the database.
- Provide the web server, application server, and database server with room to expand, where that is practicable. Propose which database this expansion requirement applies to. The Engineer approves it.
- Provide the database server with room to expand. Propose which database this expansion requirement applies to. The Engineer approves it.
